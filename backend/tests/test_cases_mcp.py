"""AC14: an agent works with test cases through a real MCP client."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Iterator
from typing import Any

import httpx2
import pytest
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from sqlalchemy import text

from tests.conftest import World, after_statement, serving
from tests.test_mcp import make_token
from tms.access import Role, UserPrincipal
from tms.core.config import Settings
from tms.features.accounts.models import User
from tms.features.cases import service
from tms.features.cases.schemas import CaseUpdate

Call = Callable[..., Awaitable[Any]]


@pytest.fixture
def mcp_url(settings: Settings, world: World) -> Iterator[str]:
    with serving(settings) as url:
        yield url


def as_agent(url: str, token: str, script: Callable[[Client, Call], Awaitable[None]]) -> None:
    """Runs `script` with a connected client. Its `call` gives the answer, or the error text."""

    async def run() -> None:
        headers = {"Authorization": f"Bearer {token}"}
        async with (
            httpx2.AsyncClient(headers=headers) as http,
            Client(streamable_http_client(url, http_client=http)) as client,
        ):

            async def call(name: str, **arguments: object) -> Any:
                result = await client.call_tool(name, arguments)
                if result.is_error:
                    return result.content[0].text  # type: ignore[union-attr]
                content: Any = result.structured_content
                return content.get("result", content)

            await script(client, call)

    asyncio.run(run())


def test_the_server_offers_seven_tools_and_none_deletes(world: World, mcp_url: str) -> None:
    project = world.project("web", boss=Role.ADMIN)

    async def script(client: Client, _: Call) -> None:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        assert set(tools) == {
            "search_test_cases",
            "get_test_case",
            "create_test_case",
            "update_test_case",
            "archive_test_case",
            "list_pending_reviews",
            "submit_case_review",
        }
        help_text = tools["update_test_case"].description or ""
        for part in (
            "Read it with get_test_case first",
            "replaces the whole list",
            "stale_revision",
        ):
            assert part in help_text
        # So a client can see it before it calls.
        assert all(t.input_schema["additionalProperties"] is False for t in tools.values())

    as_agent(mcp_url, make_token(world, project, "claude")[1], script)


def test_an_agent_creates_reads_updates_and_archives(world: World, mcp_url: str) -> None:
    project = world.project("web", boss=Role.ADMIN)
    url = f"/api/v1/projects/{project}/test-cases"
    boss = world.login("boss")
    steps = [{"action": "Open", "data": "", "expected": "It opens"}]

    async def script(_: Client, call: Call) -> None:
        made = await call("create_test_case", title="Pay", steps=steps, priority="high")
        assert (made["key"], made["version"], made["steps"]) == ("TC-1", 1, steps)
        assert await call("get_test_case", key="tc-1") == made
        assert await call("update_test_case", key="TC-1", revision=1, title="Pay") == made

        changed = await call("update_test_case", key="TC-1", revision=1, title="Pay by card")
        assert (changed["version"], changed["steps"]) == (2, steps)
        old = await call("get_test_case", key="TC-1", version=1)
        assert (old["version"], old["title"]) == (1, "Pay")

        refused = await call("update_test_case", key="TC-1", revision=1, title="Other")
        assert "stale_revision: claude (AI agent) changed this test case" in refused
        assert await call("get_test_case", key="TC-1") == changed

        assert "steps.0.action" in await call(
            "update_test_case", key="TC-1", revision=2, steps=[{"action": ""}]
        )
        assert "such as TC-1" in await call("create_test_case", title="Pay", key="nope")
        assert "not_found: Test case not found." in await call("get_test_case", key="TC-9")
        assert "conflict:" in await call("create_test_case", title="Pay", key="TC-1")
        assert (await call("archive_test_case", key="TC-1"))["is_archived"] is True
        assert "conflict:" in await call("update_test_case", key="TC-1", revision=3, title="x")

    as_agent(mcp_url, make_token(world, project, "claude", role="qa_engineer")[1], script)
    case = world.client.get(f"{url}/TC-1", headers=boss).json()
    assert (case["created_by"], case["updated_by"]) == ("claude (AI agent)",) * 2
    rows = [(row.action, row.actor_ref) for row in world.audit() if "test_case" in row.action]
    assert rows == [
        ("test_case.create", "agent:claude"),
        ("test_case.update", "agent:claude"),
        ("test_case.archive", "agent:claude"),
    ]


def test_a_viewer_token_only_reads_and_only_its_own_project(world: World, mcp_url: str) -> None:
    project = world.project("web", boss=Role.ADMIN)
    other = world.project("other", boss=Role.ADMIN)
    for number, key in ((project, "WEB-1"), (other, "OTHER-1")):
        world.client.post(
            f"/api/v1/projects/{number}/test-cases",
            json={"title": "Pay", "key": key},
            headers=world.login("boss"),
        )
    before = len(world.audit())

    async def script(_: Client, call: Call) -> None:
        assert (await call("get_test_case", key="WEB-1"))["title"] == "Pay"
        assert "not_found: Test case not found." in await call("get_test_case", key="OTHER-1")
        for refused in (
            await call("create_test_case", title="New"),
            await call("update_test_case", key="WEB-1", revision=1, title="New"),
            await call("archive_test_case", key="WEB-1"),
        ):
            assert "forbidden:" in refused

    as_agent(mcp_url, make_token(world, project, "reader")[1], script)
    assert len(world.audit()) == before + 1  # The token itself.


def test_what_a_tool_cannot_use_is_refused_with_the_reason(
    world: World, mcp_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    project = world.project("web", boss=Role.ADMIN)

    async def script(_: Client, call: Call) -> None:
        refused = await call("create_test_case", title="P", precondition="lost", step=[1])
        assert "create_test_case has no argument precondition, step." in refused
        assert "preconditions, steps" in refused
        made = await call("create_test_case", title="P")
        assert made["key"] == "TC-1"  # The refused call used no number.
        refused = await call("update_test_case", key="TC-1", revision=1, expected="x")
        assert "has no argument expected." in refused
        assert "ctx" not in refused
        assert "no argument ctx" in await call("get_test_case", key="TC-1", ctx="x")
        assert await call("get_test_case", key="TC-1") == made
        # Lists that a client sends as JSON text still work.
        changed = await call("update_test_case", key="TC-1", revision=1, steps='[{"action": "Go"}]')
        assert changed["steps"][0]["action"] == "Go"

        for arguments in ({"key": "TC-1", "version": 99999999999}, {"key": "TC\x00-1"}):
            answer = await call("get_test_case", **arguments)
            assert "validation_error: A value is too large, or contains" in answer
        assert "validation_error:" in await call("archive_test_case", key="\x00")

    as_agent(mcp_url, make_token(world, project, "claude", role="qa_engineer")[1], script)
    assert [r.message for r in caplog.records if r.levelname == "ERROR"] == []


def test_a_case_deleted_during_the_read_is_there_or_not_found(world: World, mcp_url: str) -> None:
    project = world.project("web", boss=Role.ADMIN)
    with world.database.transaction() as session:
        boss = UserPrincipal(session.query(User).one())

    def delete() -> None:
        with world.database.transaction() as session:
            session.execute(text("SET LOCAL lock_timeout = '2s'"))
            service.delete_case(session, boss, project, "AB-1")

    async def script(_: Client, call: Call) -> None:
        for version in ({}, {"version": 1}):
            number, happened, answers = 0, True, set()
            while happened:
                number += 1
                made = await call("create_test_case", key="AB-1", title="P")
                assert made["key"] == "AB-1"
                with after_statement(number, delete) as was_deleted:
                    answer = await call("get_test_case", key="AB-1", **version)
                    happened = was_deleted()
                if isinstance(answer, str):
                    assert "not_found: Test case not found." in answer
                else:
                    assert (answer["title"], answer["version"]) == ("P", 1)
                answers.add(type(answer))
            assert answers == {str, dict}  # Both sides of the read were tried.
            delete()

    as_agent(mcp_url, make_token(world, project, "claude", role="qa_engineer")[1], script)


def test_after_a_conflict_an_agent_sends_only_its_own_change(world: World, mcp_url: str) -> None:
    project = world.project("web", boss=Role.ADMIN)
    with world.database.transaction() as session:
        boss = UserPrincipal(session.query(User).one())

    async def script(_: Client, call: Call) -> None:
        await call("create_test_case", title="P", steps=[{"action": "Go"}])
        with world.database.transaction() as session:
            data = CaseUpdate(revision=1, priority="critical", preconditions="Ready")
            service.update_case(session, boss, project, "TC-1", data)
        refused = await call("update_test_case", key="TC-1", revision=1, title="Q")
        assert "stale_revision" in refused
        latest = await call("get_test_case", key="TC-1")
        saved = await call("update_test_case", key="TC-1", revision=latest["revision"], title="Q")
        kept = ("priority", "kind", "status", "preconditions", "steps")
        assert saved["title"] == "Q"
        assert [saved[name] for name in kept] == [latest[name] for name in kept]
        assert (saved["priority"], saved["preconditions"]) == ("critical", "Ready")

    as_agent(mcp_url, make_token(world, project, "claude", role="qa_engineer")[1], script)


def test_an_agent_finds_the_same_cases_in_the_same_order(world: World, mcp_url: str) -> None:
    """AC17 of S03."""
    project = world.project("web", boss=Role.ADMIN)
    other = world.project("other", boss=Role.ADMIN)
    boss = world.login("boss")
    url = f"/api/v1/projects/{project}/test-cases"
    for number, title in enumerate(["Sing in", "Pay by card", "Card list", "Contraseña", "Card"]):
        body: dict[str, Any] = {
            "title": title,
            "tags": ["Smoke"] if number % 2 else ["smoke", "slow"],
        }
        body |= {"priority": ("low", "high")[number % 2], "steps": [{"action": "Use a card"}]}
        assert world.client.post(url, json=body, headers=boss).status_code == 201
    world.client.post(
        f"/api/v1/projects/{other}/test-cases",
        json={"title": "Card", "key": "OTHER-1", "tags": ["secret"]},
        headers=boss,
    )

    async def script(client: Client, call: Call) -> None:
        searches: list[dict[str, Any]] = [
            {},
            {"q": "card"},
            {"q": "tc-1"},
            {"q": "contrasena"},
            {"q": "card", "sort": "title", "limit": 2},
            {"tags": ["smoke", "slow"]},
            {"tags": ["slow", "nope"], "tag_match": "any", "sort": "priority"},
            {"priority": ["high"], "status": ["draft"], "kind": ["manual", "automated"]},
            {"archived": True},
        ]
        for arguments in searches:
            answer = await call("search_test_cases", **arguments)
            same = world.client.get(f"{url}/search", params=arguments, headers=boss)
            assert answer == same.json(), arguments
            assert all("steps" not in item for item in answer["items"])
        assert len((await call("search_test_cases", q="card"))["items"]) == 5

        first = await call("search_test_cases", q="card", limit=2)
        rest = await call("search_test_cases", q="card", limit=50, cursor=first["next_cursor"])
        assert len({item["key"] for item in first["items"] + rest["items"]}) == 5
        for wrong in (
            {"q": "pay", "cursor": first["next_cursor"]},
            {"cursor": "x"},
            {"sort": "relevance"},
            {"limit": 51},
            {"priority": ["urgent"]},
            {"q": "a\x00b"},
        ):
            refused = await call("search_test_cases", **wrong)
            assert isinstance(refused, str), wrong
            assert "OTHER" not in refused
        cursor_error = await call("search_test_cases", cursor="x")
        assert "validation_error: This cursor does not belong to this search." in cursor_error

        templates = await client.list_resource_templates()
        assert [t.uri_template for t in templates.resource_templates] == [
            "tms://{project_slug}/tags"
        ]
        content = (await client.read_resource("tms://web/tags")).contents[0]
        assert content.mime_type == "application/json"
        listed = json.loads(content.text)  # type: ignore[union-attr]
        assert listed == world.client.get(f"/api/v1/projects/{project}/tags", headers=boss).json()
        assert [(tag["name"], tag["case_count"]) for tag in listed] == [("slow", 3), ("smoke", 5)]
        for slug in ("other", "nothing"):
            with pytest.raises(MCPError, match="not_found: Project not found"):
                await client.read_resource(f"tms://{slug}/tags")

    as_agent(mcp_url, make_token(world, project, "reader")[1], script)


def test_an_agent_writes_tags(world: World, mcp_url: str) -> None:
    project = world.project("web", boss=Role.ADMIN)

    async def script(_: Client, call: Call) -> None:
        made = await call("create_test_case", title="Pay", tags=["Smoke  Test", "b"])
        assert made["tags"] == ["b", "smoke test"]
        kept = await call("update_test_case", key="TC-1", revision=1, priority="high")
        assert kept["tags"] == ["b", "smoke test"]
        changed = await call("update_test_case", key="TC-1", revision=2, tags=["c"])
        assert (changed["tags"], changed["version"], changed["revision"]) == (["c"], 1, 3)
        assert (await call("update_test_case", key="TC-1", revision=3, tags=["C"])) == changed
        cleared = await call("update_test_case", key="TC-1", revision=3, tags=[])
        assert cleared["tags"] == []
        assert "comma" in await call("update_test_case", key="TC-1", revision=4, tags=["a,b"])
        too_many = [f"t{number}" for number in range(21)]
        assert "at most 20 tags" in await call("create_test_case", title="P", tags=too_many)

    as_agent(mcp_url, make_token(world, project, "claude", role="qa_engineer")[1], script)
    refs = {row.actor_ref for row in world.audit() if row.entity_type in ("tag", "test_case")}
    assert refs == {"agent:claude"}


def test_an_agent_sees_shared_steps_in_full_and_keeps_the_link(world: World, mcp_url: str) -> None:
    """AC15 of S04."""
    project = world.project("web", boss=Role.ADMIN)
    boss = world.login("boss")
    texts = [{"action": "Open", "data": "", "expected": ""}, {"action": "Enter the password"}]
    made = world.client.post(
        f"/api/v1/projects/{project}/shared-steps",
        json={"name": "Sign in", "steps": texts},
        headers=boss,
    ).json()
    use = {"shared_step_id": made["id"]}
    pay = {"action": "Pay", "data": "", "expected": ""}

    async def script(client: Client, call: Call) -> None:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        for name in ("create_test_case", "update_test_case"):
            assert '{"shared_step_id": 4}' in (tools[name].description or "")
        assert "loses the link" in (tools["update_test_case"].description or "")

        case = await call("create_test_case", title="Pay", steps=[use, pay])
        assert case["steps"] == [use | {"name": "Sign in", "steps": made["steps"]}, pay]
        assert await call("get_test_case", key="TC-1") == case
        old = await call("get_test_case", key="TC-1", version=1)
        assert old["steps"] == case["steps"]
        # Sent back as it was read, it is still the same shared step.
        same = await call("update_test_case", key="TC-1", revision=1, steps=case["steps"])
        assert same == case
        assert "not_found: Shared step not found." in await call(
            "update_test_case", key="TC-1", revision=1, steps=[{"shared_step_id": 99}]
        )
        assert "steps.0.expect" in await call(
            "update_test_case", key="TC-1", revision=1, steps=[use | {"expect": "x"}]
        )
        plain = await call("update_test_case", key="TC-1", revision=1, steps=[pay])
        assert (plain["version"], plain["steps"]) == (2, [pay])

    as_agent(mcp_url, make_token(world, project, "claude", role="qa_engineer")[1], script)


def test_an_agent_reads_the_queue_and_gives_feedback(world: World, mcp_url: str) -> None:
    """AC11 and AC14 of S05."""
    project = world.project("web", boss=Role.ADMIN)
    boss = world.login("boss")
    url = f"/api/v1/projects/{project}"
    for title in ("First", "Second", "Third"):
        world.client.post(f"{url}/test-cases", json={"title": title}, headers=boss)
    for key in ("TC-2", "TC-1"):
        body = {"version": 1}
        world.client.post(f"{url}/test-cases/{key}/submit-review", json=body, headers=boss)

    def get(path: str) -> Any:
        return world.client.get(url + path, headers=boss).json()

    async def lead(client: Client, call: Call) -> None:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        assert "Only a person can approve" in json.dumps(tools["submit_case_review"].input_schema)
        assert await call("list_pending_reviews") == get("/reviews/queue")
        first = await call("list_pending_reviews", limit=1)
        assert ([item["key"] for item in first["items"]], first["total"]) == (["TC-2"], 2)
        rest = await call("list_pending_reviews", limit=1, cursor=first["next_cursor"])
        assert [item["key"] for item in rest["items"]] == ["TC-1"]

        feedback = {"key": "tc-2", "version": 1, "comment": "Add test data"}
        # Its input does not know the word, and the service refuses it too: see AC11.
        assert "decision" in await call("submit_case_review", decision="approve", **feedback)
        old = await call(
            "submit_case_review", decision="request_changes", **feedback | {"version": 2}
        )
        assert "TC-2 has no version 2. It is at version 1. Nothing was saved." in old
        assert "stale_version" in old
        empty = await call("submit_case_review", decision="comment", **feedback | {"comment": " "})
        assert "validation_error: Write a comment." in empty
        assert "no argument vote" in await call(
            "submit_case_review", decision="comment", vote=1, **feedback
        )
        assert get("/test-cases/TC-2")["review"]["status"] == "pending"
        await call("submit_case_review", decision="comment", **feedback)
        made = await call("submit_case_review", decision="request_changes", **feedback)
        listed = get("/test-cases/TC-2/reviews")
        assert listed[0] == made
        assert [(row["action"], row["created_by"]) for row in listed[:2]] == [
            ("changes_requested", "claude (AI agent)"),
            ("commented", "claude (AI agent)"),
        ]
        case = await call("get_test_case", key="TC-2")
        assert case["review"]["status"] == "changes_requested"
        assert [item["key"] for item in (await call("list_pending_reviews"))["items"]] == ["TC-1"]

    as_agent(mcp_url, make_token(world, project, "claude", role="qa_lead")[1], lead)

    async def viewer(client: Client, call: Call) -> None:
        assert (await call("list_pending_reviews"))["total"] == 1
        body = {"key": "TC-1", "version": 1, "comment": "Hm", "decision": "comment"}
        assert "forbidden" in await call("submit_case_review", **body)

    as_agent(mcp_url, make_token(world, project, "reader")[1], viewer)
