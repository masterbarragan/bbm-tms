from typing import Any

from mcp.server.mcpserver import Context, MCPServer

from tms.features.tags import service
from tms.features.tags.schemas import TagOut
from tms.mcp_server import mcp_call, own_project


def register(server: MCPServer[Any]) -> None:
    @server.resource("tms://{project_slug}/tags", mime_type="application/json")
    def tags(project_slug: str, ctx: Context) -> list[TagOut]:
        """The tags of the project, each with its number of test cases."""
        with mcp_call(ctx) as (session, principal):
            project = own_project(session, principal, project_slug)
            return service.list_tags(session, principal, project.id)
