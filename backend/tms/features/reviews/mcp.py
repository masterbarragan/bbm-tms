"""Review tools. An agent gives feedback, and a person approves."""

from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp_types import ToolAnnotations
from pydantic import Field

from tms.features.cases.mcp import Key
from tms.features.reviews import service
from tms.features.reviews.schemas import Comment, ReviewCreate, ReviewOut, ReviewQueue
from tms.mcp_server import mcp_call


def register(server: MCPServer[Any]) -> None:
    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def list_pending_reviews(
        ctx: Context,
        limit: Annotated[int, Field(ge=1, le=50)] = 50,
        cursor: Annotated[str | None, Field(description="`next_cursor` of the page before")] = None,
    ) -> ReviewQueue:
        """List the test cases that wait for a review, longest waiting first.

        Read one with get_test_case. If it has an `approved_version`, compare it with
        that version to see what is new.
        """
        with mcp_call(ctx) as (session, principal):
            return service.list_waiting(
                session, principal, principal.project_id, limit=limit, cursor=cursor
            )

    @server.tool(annotations=ToolAnnotations(destructive_hint=False))
    def submit_case_review(
        key: Key,
        version: Annotated[
            int, Field(description="The `version` from get_test_case that your feedback is about")
        ],
        decision: Annotated[
            Literal["comment", "request_changes"],
            Field(
                description="`request_changes` takes a waiting case out of the queue and needs a "
                "token with the qa_lead role. Only a person can approve, in the app."
            ),
        ],
        comment: Comment,
        ctx: Context,
    ) -> ReviewOut:
        """Give feedback on a test case. It stays in the history of the case with your name.

        `stale_version` means that the case changed after you read it, and nothing was
        saved. Read it again and check whether your feedback still applies.
        """
        data = ReviewCreate(version=version, decision=decision, comment=comment)
        with mcp_call(ctx) as (session, principal):
            return service.add_review(session, principal, principal.project_id, key, data)
