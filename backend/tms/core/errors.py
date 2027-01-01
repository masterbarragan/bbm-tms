"""Every error leaves the API as {"error": {"code", "message", "details"}}."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("tms")


class AppError(Exception):
    """Raised by services. The API and MCP turn it into their own error shape."""

    status = 400
    code = "bad_request"

    def __init__(self, message: str, *, field: str | None = None) -> None:
        """Name the `field` a problem is about, and a form shows the message there."""
        super().__init__(message)
        self.message = message
        self.field = field


class Unauthorized(AppError):
    status = 401
    code = "unauthorized"


class Forbidden(AppError):
    status = 403
    code = "forbidden"


class NotFound(AppError):
    status = 404
    code = "not_found"


class CaseNotFound(NotFound):
    """The test case itself is not there, and not its project or one of its versions."""

    code = "case_not_found"


class Conflict(AppError):
    status = 409
    code = "conflict"


class StaleRevision(Conflict):
    """Someone else changed the thing since the caller read it."""

    code = "stale_revision"


class StaleVersion(Conflict):
    """The review is about a version of the test case that is not the current one."""

    code = "stale_version"


class Invalid(AppError):
    """For rules that need more than the field itself. The schemas check the rest."""

    status = 422
    code = "validation_error"


class PayloadTooLarge(AppError):
    status = 413
    code = "payload_too_large"


class RequestTimeout(AppError):
    status = 408
    code = "request_timeout"


class Busy(AppError):
    status = 503
    code = "busy"


class PreviewOutdated(Conflict):
    """The import would do something else than its preview said."""

    code = "preview_outdated"


class IdempotencyKeyReused(Conflict):
    """The key belongs to another request."""

    code = "idempotency_key_reused"


class TooManyRequests(AppError):
    status = 429
    code = "too_many_requests"


# PostgreSQL refuses a NUL character in text and a number too big for its column.
UNSTORABLE = "A value is too large, or contains a character that cannot be stored."

HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    413: "payload_too_large",
}


MAX_DETAILS = 100
"""A request can have thousands of mistakes. Nobody reads them all."""


def error_response(
    status: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    if status == 401:
        headers = {"WWW-Authenticate": "Bearer", **(headers or {})}
    body = {"error": {"code": code, "message": message, "details": details or []}}
    return JSONResponse(body, status_code=status, headers=headers)


def app_error_response(exc: AppError) -> JSONResponse:
    details = [{"field": exc.field, "message": exc.message}] if exc.field else None
    return error_response(exc.status, exc.code, exc.message, details)


def database_error_response(exc: OperationalError) -> JSONResponse:
    logger.error("Database unavailable: %s", exc.orig)
    return error_response(
        503,
        "database_unavailable",
        "The database is not answering. Try again in a moment.",
        headers={"Retry-After": "5"},
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return app_error_response(exc)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        code = HTTP_CODES.get(exc.status_code, "http_error")
        headers = dict(exc.headers) if exc.headers else None
        return error_response(exc.status_code, code, str(exc.detail), headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # The rejected input is left out on purpose: it can be a password.
        details = [
            {
                "field": ".".join(str(part)[:100] for part in error["loc"][1:]),
                "message": error["msg"].removeprefix("Value error, "),
            }
            for error in exc.errors()[:MAX_DETAILS]
        ]
        return error_response(422, "validation_error", "Some fields are not valid.", details)

    @app.exception_handler(DataError)
    async def value_error(_: Request, exc: DataError) -> JSONResponse:
        return error_response(422, "validation_error", UNSTORABLE)

    @app.exception_handler(OperationalError)
    async def database_error(_: Request, exc: OperationalError) -> JSONResponse:
        return database_error_response(exc)


class UnhandledErrorMiddleware:
    """Turns unexpected errors into a 500 inside the CORS layer.

    Starlette's own handler sits outside CORS, so a browser would report a
    blocked request instead of the error.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracked_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except HTTPException:
            raise
        except Exception:
            if started:
                raise
            logger.exception("Unhandled error on %s %s", scope["method"], scope["path"])
            response = error_response(500, "internal_error", "Something went wrong on the server.")
            await response(scope, receive, send)
