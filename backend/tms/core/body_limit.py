from collections import deque

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from tms.core.errors import error_response


class BodyLimitMiddleware:
    """Refuses request bodies over `max_bytes` with a 413 in our error format.

    FastAPI's own `max_body_size` answers from outside the CORS layer, so a
    browser would show a network failure instead of the reason.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdecimal() and int(declared) > self.max_bytes:
            await self._refuse(scope, receive, send)
            return

        # Always count what arrives, too. The server ignores Content-Length when
        # the body is also chunked, so a small declared size proves nothing.
        held: deque[Message] = deque()
        size = 0
        while True:
            message = await receive()
            held.append(message)
            size += len(message.get("body", b""))
            if size > self.max_bytes:
                await self._refuse(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        async def replay() -> Message:
            return held.popleft() if held else await receive()

        await self.app(scope, replay, send)

    async def _refuse(self, scope: Scope, receive: Receive, send: Send) -> None:
        message = f"The request is larger than the limit of {self.max_bytes // 1024} KB."
        await error_response(413, "payload_too_large", message)(scope, receive, send)
