"""The MCP server at /mcp: Streamable HTTP, authenticated with project API tokens.

Features add tools and resources in their own `mcp.py`:

    def register(server: MCPServer) -> None:
        @server.tool()
        def get_thing(key: str, ctx: Context) -> ThingOut:
            with mcp_call(ctx) as (session, principal):
                return service.get_thing(session, principal, principal.project_id, key)
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ResourceError
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.types import Receive, Scope, Send

from tms.access import API_TOKEN_PREFIX, TokenPrincipal, authenticate_token
from tms.core.config import Settings
from tms.core.db import Database
from tms.core.errors import AppError, Unauthorized, error_response
from tms.core.registry import feature_modules


def create_mcp_server(settings: Settings) -> MCPServer[Any]:
    server: MCPServer[Any] = MCPServer(
        "bbm-tms",
        title="BBM TMS",
        instructions="Test management system. Calls work in the project the token belongs to.",
        log_level=None,
        subscriptions=False,
    )
    for module in feature_modules("mcp"):
        module.register(server)
    # Stateless: sessions kept in memory would be lost each time Render sleeps.
    server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        max_request_body_size=settings.max_body_bytes,
        transport_security=TransportSecuritySettings(
            # A bearer token is required, so only the Origin check is needed.
            validate_host=False,
            allowed_origins=settings.cors_origins,
        ),
    )
    return server


class McpEndpoint:
    """Checks the project token on every request, then hands over to the MCP server."""

    def __init__(self, server: MCPServer[Any], database: Database) -> None:
        self._server = server
        self._database = database

    def _authenticate(self, header: str) -> TokenPrincipal:
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.startswith(API_TOKEN_PREFIX):
            raise Unauthorized("The MCP server needs a project API token.")
        with self._database.transaction() as session:
            return authenticate_token(session, token)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        header = Request(scope).headers.get("authorization", "")
        try:
            principal = await run_in_threadpool(self._authenticate, header)
        except AppError as exc:
            await error_response(exc.status, exc.code, exc.message)(scope, receive, send)
            return
        state = {**scope.get("state", {}), "principal": principal, "database": self._database}
        await self._server.session_manager.handle_request({**scope, "state": state}, receive, send)


@contextmanager
def mcp_call(ctx: Context[Any, Any]) -> Iterator[tuple[Session, TokenPrincipal]]:
    """A transaction and the calling token, for use inside a tool or resource.

    Our own errors become a ResourceError. The SDK passes its message on to the
    client from both, whereas a ToolError raised in a resource is hidden as a crash.
    """
    request = cast(Request, ctx.request_context.request)
    database: Database = request.state.database
    try:
        with database.transaction() as session:
            yield session, request.state.principal
    except AppError as exc:
        raise ResourceError(f"{exc.code}: {exc.message}") from exc
