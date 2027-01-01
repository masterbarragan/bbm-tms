import asyncio
import re
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from weakref import WeakValueDictionary

from sqlalchemy.exc import OperationalError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from tms.core.errors import (
    AppError,
    Busy,
    PayloadTooLarge,
    RequestTimeout,
    app_error_response,
    database_error_response,
)


@dataclass(frozen=True)
class LargeBodies:
    """The requests that may be larger than the others, and what keeps them from using up
    the memory of a small server."""

    path: str
    """A pattern for the whole path. Its first group goes to `admit`."""
    max_bytes: int
    admit: Callable[[Headers, str], str]
    """Runs before a large body is read. Says who is calling, or raises an `AppError`."""
    held: int = 4
    """How many can be in memory and wait for their turn. One caller has at most one of them,
    so nobody who sends slowly keeps the others waiting."""
    seconds_to_start: float = 30
    seconds_to_send: float = 30 * 60
    """In all. A slow line needs about that long for a file of the largest size."""
    seconds_of_silence: float = 30
    """In each of these, at least `least_progress` bytes have to arrive. Someone who sends
    byte by byte does not hold a place for longer."""
    least_progress: int = 128 * 1024
    seconds_for_a_turn: float = 120


class _Gone(Exception):
    """The caller hung up."""


class BodyLimitMiddleware:
    """Refuses request bodies over `max_bytes` with a 413 in our error format.

    FastAPI's own `max_body_size` answers from outside the CORS layer, so a
    browser would show a network failure instead of the reason.

    Large ones have a limit of their own. They are read after a check of who is calling, a few
    at a time, and the app gets one after the other: reading a file takes many times its size.
    """

    def __init__(self, app: ASGIApp, max_bytes: int, large: LargeBodies | None = None) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.large = large
        self._held = asyncio.Semaphore(large.held if large else 1)
        self._turn = asyncio.Semaphore(1)
        self._callers: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        large, place = self.large, None
        if large and scope["method"] == "POST":
            place = re.fullmatch(large.path, scope["path"])
        try:
            if large and place:
                await self._call_large(large, place[1], scope, receive, send)
            else:
                body = _Body(receive)
                body.check_declared(scope, self.max_bytes)
                await body.read(self.max_bytes)
                await self.app(scope, body.replay, send)
        except AppError as exc:
            await app_error_response(exc)(scope, receive, send)
        except OperationalError as exc:
            await database_error_response(exc)(scope, receive, send)
        except _Gone:
            return

    async def _call_large(
        self, large: LargeBodies, place: str, scope: Scope, receive: Receive, send: Send
    ) -> None:
        body = _Body(receive)
        declared = body.check_declared(scope, large.max_bytes)
        if declared <= self.max_bytes and await body.read(self.max_bytes, or_stop=True):
            await self.app(scope, body.replay, send)
            return
        caller = await run_in_threadpool(large.admit, Headers(scope=scope), place)
        lock = self._callers.setdefault(caller, asyncio.Lock())
        async with (
            _entered(lock, large.seconds_to_start),
            _entered(self._held, large.seconds_to_start),
        ):
            try:
                async with asyncio.timeout(large.seconds_to_send):
                    await body.read_steadily(large)
            except TimeoutError:
                raise RequestTimeout("Sending the file took too long. Try again.") from None
            await _enter(self._turn, large.seconds_for_a_turn)
        is_over = False

        def end_turn() -> None:
            nonlocal is_over
            if not is_over:
                is_over = True
                self._turn.release()

        async def send_after_turn(message: Message) -> None:
            # The answer is ready. Someone who takes it slowly does not keep the turn.
            end_turn()
            await send(message)

        try:
            await self.app(scope, body.replay, send_after_turn)
        finally:
            end_turn()


async def _enter(lock: asyncio.Lock | asyncio.Semaphore, seconds: float) -> None:
    try:
        async with asyncio.timeout(seconds):
            await lock.acquire()
    except TimeoutError:
        raise Busy("The server is busy with other files. Try again in a moment.") from None


@asynccontextmanager
async def _entered(lock: asyncio.Lock | asyncio.Semaphore, seconds: float) -> AsyncIterator[None]:
    await _enter(lock, seconds)
    try:
        yield
    finally:
        lock.release()


class _Body:
    """What was read of a request, to be read again by the app."""

    def __init__(self, receive: Receive) -> None:
        self._receive = receive
        self._messages: deque[Message] = deque()
        self._size = 0

    def check_declared(self, scope: Scope, max_bytes: int) -> int:
        declared = Headers(scope=scope).get("content-length", "")
        size = int(declared) if declared.isdecimal() else 0
        if size > max_bytes:
            raise _too_large(max_bytes)
        return size

    async def read_steadily(self, large: LargeBodies) -> None:
        while True:
            async with asyncio.timeout(large.seconds_of_silence):
                enough = self._size + large.least_progress
                while self._size < enough:
                    if await self._read_one(large.max_bytes, until_gone=True):
                        return

    async def read(self, max_bytes: int, *, or_stop: bool = False) -> bool:
        """Read to the end. False if there is more than `max_bytes`, and `or_stop` is set.

        Always count what arrives. The server ignores Content-Length when the body is also
        chunked, so a small declared size proves nothing.
        """
        while True:
            if or_stop and self._size > max_bytes:
                return False
            if await self._read_one(max_bytes):
                return True

    async def _read_one(self, max_bytes: int, *, until_gone: bool = False) -> bool:
        """Read the next part, unless the last one is there. Then it returns True."""
        if self._size > max_bytes:
            raise _too_large(max_bytes)
        if self._messages and not self._messages[-1].get("more_body", False):
            return True
        message = await self._receive()
        if until_gone and message["type"] == "http.disconnect":
            raise _Gone
        self._messages.append(message)
        self._size += len(message.get("body", b""))
        return False

    async def replay(self) -> Message:
        return self._messages.popleft() if self._messages else await self._receive()


def _too_large(max_bytes: int) -> PayloadTooLarge:
    return PayloadTooLarge(f"The request is larger than the limit of {max_bytes // 1024} KB.")
