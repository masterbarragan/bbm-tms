"""Large request bodies: who may send them, and how many at once."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from starlette.datastructures import Headers
from starlette.types import Message, Receive, Scope, Send

from tms.core.body_limit import BodyLimitMiddleware, LargeBodies
from tms.core.errors import Unauthorized

SMALL, LARGE = 10, 100


class Server:
    """The middleware in front of an app that notes what reaches it."""

    def __init__(self, work: Callable[[], Awaitable[None]] | None = None, **limits: Any) -> None:
        self.work = work
        self.running = self.most = 0
        self.sizes: list[int] = []
        large = LargeBodies(path="/import/([0-9]+)", max_bytes=LARGE, admit=self.admit, **limits)
        self.middleware = BodyLimitMiddleware(self.app, SMALL, large)

    def admit(self, headers: Headers, _: str) -> str:
        if "authorization" not in headers:
            raise Unauthorized("Sign in first.")
        return headers["authorization"]

    async def app(self, _: Scope, receive: Receive, send: Send) -> None:
        self.running += 1
        self.most = max(self.most, self.running)
        try:
            size, more = 0, True
            while more:
                message = await receive()
                size += len(message.get("body", b""))
                more = message.get("more_body", False)
            self.sizes.append(size)
            await (self.work() if self.work else asyncio.sleep(0.01))
        finally:
            self.running -= 1
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})


class Call:
    def __init__(
        self,
        caller: str | None = "leo",
        *,
        declared: int | None = None,
        method: str = "POST",
        path: str = "/import/1",
    ) -> None:
        headers = {"authorization": caller, "content-length": declared and str(declared)}
        self.scope = {
            "type": "http",
            "method": method,
            "path": path,
            "headers": [(k.encode(), v.encode()) for k, v in headers.items() if v],
        }
        self.read = 0
        self.body: asyncio.Queue[Message] = asyncio.Queue()
        self.status = 0
        self.answer = b""
        self.can_answer = asyncio.Event()
        self.can_answer.set()

    def put(self, size: int, *, more: bool = False) -> Call:
        self.body.put_nowait({"type": "http.request", "body": b"x" * size, "more_body": more})
        return self

    async def run(self, server: Server) -> Call:
        async def receive() -> Message:
            message = await self.body.get()
            self.read += len(message.get("body", b""))
            return message

        async def send(message: Message) -> None:
            await self.can_answer.wait()
            self.status = message.get("status", self.status)
            self.answer += message.get("body", b"")

        await server.middleware(self.scope, receive, send)
        return self

    @property
    def code(self) -> str:
        return str(json.loads(self.answer)["error"]["code"])


def run(test: Callable[[], Awaitable[None]]) -> None:
    async def limited() -> None:
        async with asyncio.timeout(10):
            await test()

    asyncio.run(limited())


def test_a_large_body_is_not_read_before_it_is_clear_who_is_calling() -> None:
    async def test() -> None:
        server = Server()
        declared = await Call(None, declared=50).put(50).run(server)
        assert (declared.status, declared.code, declared.read) == (401, "unauthorized", 0)
        chunked = Call(None)
        for _ in range(10):
            chunked.put(6, more=True)
        await chunked.run(server)
        assert (chunked.status, chunked.read) == (401, 12)
        assert server.sizes == []

    run(test)


@pytest.mark.parametrize("declared", [True, False])
def test_only_post_on_the_path_takes_more_and_not_more_than_its_limit(declared: bool) -> None:
    async def test() -> None:
        server = Server()

        async def status(size: int, **where: str) -> int:
            call = Call(declared=size if declared else None, **where)
            for _ in range(size // 5):
                call.put(5, more=True)
            return (await call.put(0).run(server)).status

        assert await status(10, caller="") == 200  # The app itself refuses it.
        assert await status(100) == 200
        assert await status(105) == 413
        assert await status(15, method="PATCH") == await status(15, path="/import/x") == 413
        assert server.sizes == [10, 100]

    run(test)


def test_the_app_gets_one_large_body_after_the_other() -> None:
    async def test() -> None:
        server = Server()
        calls = [Call(f"user {n % 5}", declared=50).put(50) for n in range(20)]
        await asyncio.gather(*(call.run(server) for call in calls))
        assert [call.status for call in calls] == [200] * 20
        assert server.most == 1

    run(test)


def test_someone_who_sends_slowly_only_blocks_themselves() -> None:
    async def test() -> None:
        server = Server(held=2, seconds_to_start=0.1, seconds_to_send=0.5)
        slow = [Call("slow", declared=50).put(20, more=True) for _ in range(3)]
        waiting = [asyncio.create_task(call.run(server)) for call in slow]
        await asyncio.sleep(0.01)
        quick = await Call("quick", declared=50).put(50).run(server)
        assert quick.status == 200
        await asyncio.gather(*waiting)
        # Any of them can be the first: the check of who is calling runs in threads.
        assert sorted((call.status, call.code) for call in slow) == [
            (408, "request_timeout"),
            (503, "busy"),
            (503, "busy"),
        ]
        assert (await Call("slow", declared=50).put(50).run(server)).status == 200

    run(test)


@pytest.mark.parametrize(("part", "status"), [(10, 200), (1, 408)])
def test_a_slow_line_may_take_long_but_has_to_go_on(part: int, status: int) -> None:
    async def test() -> None:
        server = Server(seconds_of_silence=0.2, least_progress=20)
        call = Call(declared=90)
        task = asyncio.create_task(call.run(server))
        for _ in range(9):  # In all, more than twice the time of silence.
            await asyncio.sleep(0.05)
            call.put(part, more=True)
        call.put(0)
        await task
        assert call.status == status

    run(test)


def test_sending_ends_at_some_time() -> None:
    async def test() -> None:
        server = Server(seconds_to_send=0.1, least_progress=1)
        call = Call(declared=90)
        task = asyncio.create_task(call.run(server))
        for _ in range(8):
            await asyncio.sleep(0.03)
            call.put(10, more=True)
        await task
        assert (call.status, call.code) == (408, "request_timeout")

    run(test)


def test_someone_who_takes_the_answer_slowly_does_not_keep_the_turn() -> None:
    async def test() -> None:
        server = Server()
        slow = Call("slow", declared=50).put(50)
        slow.can_answer.clear()
        task = asyncio.create_task(slow.run(server))
        await asyncio.sleep(0.05)
        assert (await Call("quick", declared=50).put(50).run(server)).status == 200
        slow.can_answer.set()
        await task

    run(test)


def test_a_turn_ends_after_an_error_and_after_hanging_up() -> None:
    async def test() -> None:
        async def fail() -> None:
            raise RuntimeError("Broken")

        server = Server(fail)
        with pytest.raises(RuntimeError):
            await Call(declared=50).put(50).run(server)
        server.work = None
        gone = Call(declared=50).put(20, more=True)
        gone.body.put_nowait({"type": "http.disconnect"})
        await gone.run(server)
        cancelled = asyncio.create_task(Call(declared=50).run(server))
        await asyncio.sleep(0.02)
        cancelled.cancel()
        await asyncio.gather(cancelled, return_exceptions=True)
        assert server.sizes == [50]
        for _ in range(5):
            assert (await Call(declared=50).put(50).run(server)).status == 200

    run(test)
