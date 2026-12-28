import asyncio
import socket
import threading
import time
from collections.abc import Iterator
from urllib.parse import urlsplit

import httpx2
import pytest
import uvicorn
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import Context, MCPServer
from mcp.shared.exceptions import MCPError

from tests.conftest import World
from tms import mcp_server
from tms.access import Role
from tms.core.config import Settings
from tms.core.errors import NotFound
from tms.main import create_app

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}
ACCEPT = {"Accept": "application/json, text/event-stream"}


def make_token(world: World, project: int, name: str, kind: str = "agent") -> tuple[int, str]:
    response = world.client.post(
        f"/api/v1/projects/{project}/tokens",
        json={"name": name, "kind": kind, "role": "viewer"},
        headers=world.login("boss"),
    )
    assert response.status_code == 201, response.text
    return response.json()["id"], response.json()["token"]


def test_mcp_accepts_a_project_token_until_it_is_revoked(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    token_id, token = make_token(world, project, "claude")
    headers = {"Authorization": f"Bearer {token}", **ACCEPT}
    assert world.client.post("/mcp", json=INITIALIZE, headers=headers).status_code == 200
    world.client.delete(
        f"/api/v1/projects/{project}/tokens/{token_id}", headers=world.login("boss")
    )
    refused = world.client.post("/mcp", json=INITIALIZE, headers=headers)
    assert refused.status_code == 401
    assert refused.json()["error"]["code"] == "unauthorized"


def test_mcp_refuses_anything_but_a_project_token(world: World) -> None:
    world.project("web", boss=Role.ADMIN)
    for headers in ({}, {"Authorization": "Bearer tms_wrong"}, world.login("boss")):
        response = world.client.post("/mcp", json=INITIALIZE, headers=headers | ACCEPT)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_mcp_refuses_foreign_websites_and_oversized_bodies(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    _, token = make_token(world, project, "claude")
    headers = {"Authorization": f"Bearer {token}", **ACCEPT}
    foreign = world.client.post(
        "/mcp", json=INITIALIZE, headers=headers | {"Origin": "https://evil.example"}
    )
    assert foreign.status_code == 403
    big = INITIALIZE | {"padding": "x" * 70_000}
    assert world.client.post("/mcp", json=big, headers=headers).status_code == 413


@pytest.fixture
def live_server(settings: Settings, world: World, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """The real app on a real port, plus probe tools standing in for a feature."""

    class Probe:
        @staticmethod
        def register(server: MCPServer[None]) -> None:
            @server.tool()
            def who_am_i(ctx: Context) -> str:
                with mcp_server.mcp_call(ctx) as (_, principal):
                    return f"{principal.project_id} {principal.actor_ref} {principal.role}"

            @server.tool()
            def fail_tool(ctx: Context) -> str:
                with mcp_server.mcp_call(ctx):
                    raise NotFound("No such case.")

            @server.resource("tms://{slug}/fail")
            def fail_resource(slug: str, ctx: Context) -> str:
                with mcp_server.mcp_call(ctx):
                    raise NotFound(f"No such thing in {slug}.")

    monkeypatch.setattr(mcp_server, "feature_modules", lambda _: [Probe])
    server = uvicorn.Server(uvicorn.Config(create_app(settings), port=0, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}/mcp"
    server.should_exit = True
    thread.join(15)


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_tools_see_the_calling_token_through_a_real_client(
    world: World, live_server: str, mode: str
) -> None:
    """Both protocol generations, with calls from two projects at the same time."""
    web = world.project("web", boss=Role.ADMIN)
    other = world.project("other", boss=Role.ADMIN)
    tokens = {
        f"{web} agent:claude viewer": make_token(world, web, "claude")[1],
        f"{other} ci:gitlab viewer": make_token(world, other, "gitlab", "ci")[1],
    }

    async def ask(token: str) -> set[str]:
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx2.AsyncClient(headers=headers) as http:
            transport = streamable_http_client(live_server, http_client=http)
            async with Client(transport, mode=mode) as client:
                tools = await client.list_tools()
                assert "who_am_i" in [tool.name for tool in tools.tools]
                answers = await asyncio.gather(
                    *(client.call_tool("who_am_i", {}) for _ in range(5))
                )
                return {answer.content[0].text for answer in answers}  # type: ignore[union-attr]

    async def ask_all() -> list[set[str]]:
        return await asyncio.gather(*(ask(token) for token in tokens.values()))

    assert asyncio.run(ask_all()) == [{expected} for expected in tokens]


def test_service_errors_reach_the_client_from_tools_and_resources(
    world: World, live_server: str
) -> None:
    project = world.project("web", boss=Role.ADMIN)
    headers = {"Authorization": f"Bearer {make_token(world, project, 'claude')[1]}"}

    async def ask() -> tuple[str, str]:
        async with (
            httpx2.AsyncClient(headers=headers) as http,
            Client(streamable_http_client(live_server, http_client=http)) as client,
        ):
            result = await client.call_tool("fail_tool", {})
            assert result.is_error
            with pytest.raises(MCPError) as caught:
                await client.read_resource("tms://web/fail")
            return result.content[0].text, str(caught.value)  # type: ignore[union-attr]

    tool, resource = asyncio.run(ask())
    assert "not_found: No such case." in tool
    assert "not_found: No such thing in web." in resource


def test_a_false_content_length_does_not_lift_the_body_limit(live_server: str) -> None:
    """Over a raw socket: h11 ignores Content-Length when the body is chunked."""
    url = urlsplit(live_server)
    head = (
        "POST /api/v1/auth/login HTTP/1.1\r\nHost: localhost\r\n"
        "Content-Type: application/json\r\n"
        "Content-Length: 10\r\nTransfer-Encoding: chunked\r\n\r\n"
    )
    chunk = b"2000\r\n" + b"x" * 0x2000 + b"\r\n"
    with socket.create_connection((url.hostname, url.port), timeout=10) as conn:
        conn.sendall(head.encode())
        for _ in range(9):  # 72 KB, over the 64 KB limit. The body is never finished.
            conn.sendall(chunk)
        answer = conn.recv(4096)
    assert answer.startswith(b"HTTP/1.1 413")
