"""Test case tools. There is no tool that deletes, on purpose."""

from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from mcp_types import ToolAnnotations
from pydantic import Field

from tms.features.cases import search, service
from tms.features.cases.schemas import (
    CaseCreate,
    CaseKey,
    CaseOut,
    CasePage,
    CaseSearch,
    CaseUpdate,
    Kind,
    Preconditions,
    Priority,
    SearchCursor,
    SearchMatch,
    SearchSort,
    SearchTags,
    SearchText,
    Status,
    Steps,
    Title,
    VersionOut,
)
from tms.features.tags.schemas import TagNames
from tms.mcp_server import mcp_call

Key = Annotated[str, Field(description="Key of the test case, such as TC-1")]


def register(server: MCPServer[Any]) -> None:
    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def search_test_cases(
        ctx: Context,
        q: SearchText = "",
        tags: SearchTags = [],  # noqa: B006
        tag_match: SearchMatch = "all",
        priority: list[Priority] = [],  # noqa: B006
        kind: list[Kind] = [],  # noqa: B006
        status: list[Status] = [],  # noqa: B006
        archived: Annotated[
            bool, Field(description="Search the archived cases instead of the current ones")
        ] = False,
        sort: SearchSort = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 50,
        cursor: SearchCursor = None,
    ) -> CasePage:
        """Find test cases by key, words, a mistyped title, tags and other fields.

        Several values of one field mean any of them, and different fields narrow
        each other. Without any argument it lists every current case, newest
        first. The answer has no steps: read a case with get_test_case.
        """
        filters = CaseSearch(
            q=q,
            tags=tags,
            tag_match=tag_match,
            priority=priority,
            kind=kind,
            status=status,
            archived=archived,
            sort=sort,
            limit=limit,
            cursor=cursor,
        )
        with mcp_call(ctx) as (session, principal):
            return search.search_cases(session, principal, principal.project_id, filters)

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def get_test_case(
        key: Key,
        ctx: Context,
        version: Annotated[
            int | None, Field(description="An earlier version. Leave out for the current one.")
        ] = None,
    ) -> CaseOut | VersionOut:
        """Read a test case with its steps, or what it said at an earlier version.

        An entry in `steps` with a `shared_step_id` is a shared step: a group of
        steps that several cases use, here in full. Step numbers count every step,
        also those inside shared steps.

        The answer for the current version has the `revision` that
        update_test_case needs.
        """
        with mcp_call(ctx) as (session, principal):
            if version is None:
                return service.get_case(session, principal, principal.project_id, key)
            return service.get_version(session, principal, principal.project_id, key, version)

    @server.tool(annotations=ToolAnnotations(destructive_hint=False))
    def create_test_case(
        title: Title,
        ctx: Context,
        key: Annotated[
            CaseKey | None,
            Field(description="Leave out to get the next free key, such as TC-1."),
        ] = None,
        preconditions: Preconditions = "",
        steps: Steps = [],  # noqa: B006
        priority: Priority = "medium",
        kind: Kind = "manual",
        status: Status = "draft",
        tags: Annotated[
            TagNames,
            Field(description="Up to 20 names. tms://{project_slug}/tags has the ones in use."),
        ] = [],  # noqa: B006
    ) -> CaseOut:
        """Create a test case with its steps in order. All text is plain text.

        A tag the project does not have yet is created. {"shared_step_id": 4} in
        `steps` puts in that shared step, whose text always comes from the library.
        """
        data = CaseCreate(
            key=key,
            title=title,
            preconditions=preconditions,
            steps=steps,
            priority=priority,
            kind=kind,
            status=status,
            tags=tags,
        )
        with mcp_call(ctx) as (session, principal):
            return service.create_case(session, principal, principal.project_id, data)

    @server.tool(annotations=ToolAnnotations(destructive_hint=False))
    def update_test_case(
        key: Key,
        revision: Annotated[
            int, Field(description="The `revision` from get_test_case that your change is based on")
        ],
        ctx: Context,
        title: Title | None = None,
        preconditions: Preconditions | None = None,
        steps: Annotated[
            Steps | None, Field(description="The complete new list. It replaces all steps.")
        ] = None,
        priority: Priority | None = None,
        kind: Kind | None = None,
        status: Status | None = None,
        tags: Annotated[
            TagNames | None,
            Field(description="The complete new list. It replaces all tags. [] removes them."),
        ] = None,
    ) -> CaseOut:
        """Change a test case. Read it with get_test_case first and send its `revision`.

        Fields you leave out stay as they are. `steps` replaces the whole list,
        so send every step that should remain, not only the changed ones. The
        same goes for `tags`.

        To keep a shared step, send it as {"shared_step_id": 4}. If you replace
        `steps` without that id, the case loses the link and no longer follows
        changes of the shared step. Text that you send with the id is ignored: a
        shared step can only be changed in the app.

        `stale_revision` means someone changed the case after you read it, and
        nothing was saved. Read it again, apply your change to the new content
        and send the new revision. Do not only repeat the call with a new
        number: that would undo the other person's work.
        """
        given = {
            "title": title,
            "preconditions": preconditions,
            "steps": steps,
            "priority": priority,
            "kind": kind,
            "status": status,
            "tags": tags,
        }
        data = CaseUpdate.model_validate(
            {"revision": revision} | {k: v for k, v in given.items() if v is not None}
        )
        with mcp_call(ctx) as (session, principal):
            return service.update_case(session, principal, principal.project_id, key, data)

    @server.tool(annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=True))
    def archive_test_case(key: Key, ctx: Context) -> CaseOut:
        """Take a test case out of the normal list. It keeps its key and history.

        An archived case cannot be changed. Only a person can restore it, in the app.
        """
        with mcp_call(ctx) as (session, principal):
            return service.archive_case(session, principal, principal.project_id, key)
