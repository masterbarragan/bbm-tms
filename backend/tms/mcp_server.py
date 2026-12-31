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
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, InputRequiredResult
from mcp_types import Tool as ToolInfo
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.types import Receive, Scope, Send

from tms.access import API_TOKEN_PREFIX, TokenPrincipal, authenticate_token, open_project
from tms.core.config import Settings
from tms.core.db import Database
from tms.core.errors import UNSTORABLE, AppError, NotFound, Unauthorized, error_response
from tms.core.registry import feature_modules
from tms.features.projects.models import Project


class StrictMCPServer(MCPServer[Any]):
    """Refuses arguments a tool does not have, for the tools of every feature.

    The SDK drops them, so an agent that misspells one hears that all went well.
    """

    async def list_tools(self) -> list[ToolInfo]:
        return [
            tool.model_copy(
                update={"input_schema": {**tool.input_schema, "additionalProperties": False}}
            )
            for tool in await super().list_tools()
        ]

    async def call_tool(
        self, name: str, arguments: dict[str, Any], context: Context[Any, Any] | None = None
    ) -> CallToolResult | InputRequiredResult:
        for tool in await self.list_tools():
            known = tool.input_schema.get("properties", {})
            if tool.name == name and (unknown := sorted(arguments.keys() - known.keys())):
                raise ToolError(
                    f"validation_error: {name} has no argument {', '.join(unknown)}. "
                    f"Nothing was done. Its arguments are: {', '.join(known) or 'none'}."
                )
        return await super().call_tool(name, arguments, context)


def create_mcp_server(settings: Settings) -> MCPServer[Any]:
    server = StrictMCPServer(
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
    except DataError as exc:
        raise ResourceError(f"validation_error: {UNSTORABLE}") from exc


def own_project(session: Session, principal: TokenPrincipal, slug: str) -> Project:
    """The project of the token, if a resource address names that one."""
    project = open_project(session, principal, principal.project_id).project
    if project.slug != slug:
        raise NotFound("Project not found.")
    return project
