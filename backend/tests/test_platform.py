"""The groundwork every slice relies on."""

import json
import re
import runpy
from collections.abc import Iterator
from io import StringIO
from pathlib import Path

import pytest
from alembic import command
from dotenv import dotenv_values
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from starlette.testclient import TestClient

from tests.conftest import DatabaseSettings, World, alembic_config, database_url, make_settings
from tms.access import Role
from tms.core.config import REPO_ROOT
from tms.core.db import create_database
from tms.main import create_app

UI = "http://localhost:5173"


def test_health_needs_no_sign_in_and_no_database() -> None:
    settings = make_settings(database_url="postgresql://nobody@127.0.0.1:1/none")
    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        assert client.get("/health").json() == {"status": "ok"}
        login = client.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"})
    assert login.status_code == 503
    assert login.json()["error"]["code"] == "database_unavailable"


def test_migrations_upgrade_match_the_models_and_downgrade() -> None:
    url = database_url("_migrations")
    create_database(url, replace=True)
    config = alembic_config(url)
    command.upgrade(config, "head")
    command.check(config)
    command.downgrade(config, "base")
    engine = create_engine(url)
    assert inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()
    command.upgrade(config, "head")


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [
        ("http://localhost:5173", True),
        ("https://bbm-tms.pages.dev", True),
        ("https://1a2b3c.bbm-tms.pages.dev", True),
        ("https://my-branch.bbm-tms.pages.dev", True),
        ("https://other.pages.dev", False),
        ("https://evil-bbm-tms.pages.dev", False),
        ("https://bbm-tms.pages.dev.evil.com", False),
        ("https://bbm-tmsxpages.dev", False),
        ("http://bbm-tms.pages.dev", False),
        ("http://localhost:3000", False),
        ("null", False),
    ],
)
def test_cors_allows_only_this_project(client: TestClient, origin: str, allowed: bool) -> None:
    preflight = client.options(
        "/api/v1/projects",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert (preflight.headers.get("access-control-allow-origin") == origin) is allowed
    actual = client.get("/health", headers={"Origin": origin})
    assert ("access-control-allow-origin" in actual.headers) is allowed


@pytest.mark.parametrize(
    "hostname", ["pages.dev", "*.pages.dev", "evil.com", "https://x.pages.dev"]
)
def test_pages_hostname_must_name_one_project(hostname: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(pages_hostname=hostname)


@pytest.mark.parametrize("origins", ["*", "https://*.pages.dev", "localhost:5173"])
def test_cors_origins_must_be_exact(origins: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(cors_origins=origins)


def test_settings_errors_do_not_print_secrets() -> None:
    with pytest.raises(ValidationError) as caught:
        make_settings(auth_secret="too-short-secret")
    assert "too-short-secret" not in str(caught.value)


def test_no_pages_hostname_means_no_pages_origin() -> None:
    assert make_settings(pages_hostname=None).pages_origin_regex is None


def _chunks(size: int) -> Iterator[bytes]:
    yield b'{"email": "'
    for _ in range(size // 1000):
        yield b"x" * 1000
    yield b'", "password": "x"}'


@pytest.mark.parametrize("chunked", [False, True])
def test_oversized_bodies_get_413_that_a_browser_can_read(
    client: TestClient, chunked: bool
) -> None:
    content = _chunks(70_000) if chunked else b"".join(_chunks(70_000))
    response = client.post(
        "/api/v1/auth/login",
        content=content,
        headers={"Content-Type": "application/json", "Origin": UI},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
    assert response.headers["access-control-allow-origin"] == UI


def test_large_responses_are_compressed(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json", headers={"Accept-Encoding": "gzip"})
    assert response.headers["content-encoding"] == "gzip"
    small = client.get("/health", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in small.headers


@pytest.mark.parametrize("path", ["/nope", "/api/v1/nope"])
def test_unknown_paths_use_the_error_format(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert set(response.json()["error"]) == {"code", "message", "details"}


def test_unexpected_errors_are_readable_and_leak_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.user("ana")
    headers = world.login("ana") | {"Origin": UI}

    def explode(*_: object, **__: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr("tms.features.projects.service.list_projects", explode)
    response = world.client.get("/api/v1/projects", headers=headers)
    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == UI
    assert "secret detail" not in response.text


def test_a_failed_commit_is_never_reported_as_success(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    world.user("bob")
    headers = world.login("boss")

    def fail(_: object) -> None:
        raise OperationalError("COMMIT", {}, Exception("connection lost"))

    # Fires on the COMMIT itself, after every statement went through.
    event.listen(world.database.engine, "commit", fail)
    try:
        response = world.client.post(
            f"/api/v1/projects/{project}/members",
            json={"email": "bob@example.com", "role": "viewer"},
            headers=headers,
        )
    finally:
        event.remove(world.database.engine, "commit", fail)
    assert response.status_code == 503
    members = world.client.get(f"/api/v1/projects/{project}/members", headers=headers)
    assert [m["name"] for m in members.json()] == ["Boss"]
    assert world.audit() == []


def test_the_audit_row_and_the_change_are_saved_together(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = world.project("web", boss=Role.ADMIN)
    world.user("bob")
    headers = world.login("boss")

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("audit failed")

    with monkeypatch.context() as patch:
        patch.setattr("tms.core.audit.record", fail)
        response = world.client.post(
            f"/api/v1/projects/{project}/members",
            json={"email": "bob@example.com", "role": "viewer"},
            headers=headers,
        )
    assert response.status_code == 500
    members = world.client.get(f"/api/v1/projects/{project}/members", headers=headers)
    assert [m["name"] for m in members.json()] == ["Boss"]


@pytest.mark.parametrize("name", ["bad\x00name", "x" * 101])
def test_values_the_database_cannot_hold_are_422(world: World, name: str) -> None:
    world.user("root", superadmin=True)
    response = world.client.post(
        "/api/v1/projects", json={"name": name, "slug": "ok"}, headers=world.login("root")
    )
    assert response.status_code == 422
    huge = world.client.get(f"/api/v1/projects/{10**30}", headers=world.login("root"))
    assert huge.status_code == 422


def test_every_v1_route_needs_a_caller(app: FastAPI, client: TestClient) -> None:
    """Fails when a later slice adds a route and forgets the principal."""
    public = {("post", "/api/v1/auth/login"), ("get", "/health")}
    paths = json.loads(client.get("/api/v1/openapi.json").text)["paths"]
    checked = 0
    for path, methods in paths.items():
        for method in methods:
            if (method, path) in public:
                continue
            url = path
            while "{" in url:
                url = url[: url.index("{")] + "1" + url[url.index("}") + 1 :]
            response = client.request(method, url)
            assert response.status_code in (401, 422), (method, path)
            if response.status_code == 422:  # No body sent: the route must still declare auth.
                assert paths[path][method].get("security"), (method, path)
            checked += 1
    assert checked >= 11


# A valid body for each project route that takes one. The next test asks for it.
BODIES: dict[tuple[str, str], dict[str, object]] = {
    ("post", "/api/v1/projects/{project_id}/members"): {"email": "a@b.co", "role": "viewer"},
    ("patch", "/api/v1/projects/{project_id}/members/{user_id}"): {"role": "viewer"},
    ("post", "/api/v1/projects/{project_id}/tokens"): {
        "name": "ci",
        "kind": "ci",
        "role": "viewer",
    },
    ("post", "/api/v1/projects/{project_id}/test-cases"): {"title": "Pay"},
    ("patch", "/api/v1/projects/{project_id}/test-cases/{key}"): {"revision": 1},
    ("post", "/api/v1/projects/{project_id}/test-cases/bulk-tags"): {
        "keys": ["TC-1"],
        "add": ["smoke"],
    },
    ("post", "/api/v1/projects/{project_id}/test-cases/import/preview"): {
        "file_name": "cases.csv",
        "format": "csv",
        "content": "title\nPay\n",
    },
    ("post", "/api/v1/projects/{project_id}/test-cases/import"): {
        "file_name": "cases.csv",
        "format": "csv",
        "content": "title\nPay\n",
        "preview_hash": "x",
    },
    ("post", "/api/v1/projects/{project_id}/test-cases/{key}/submit-review"): {"version": 1},
    ("post", "/api/v1/projects/{project_id}/test-cases/{key}/reviews"): {
        "version": 1,
        "decision": "comment",
        "comment": "Clear",
    },
    ("post", "/api/v1/projects/{project_id}/tags"): {"name": "smoke"},
    ("patch", "/api/v1/projects/{project_id}/tags/{tag_id}"): {"name": "smoke"},
    ("post", "/api/v1/projects/{project_id}/shared-steps"): {
        "name": "Sign in",
        "steps": [{"action": "Open"}],
    },
    ("patch", "/api/v1/projects/{project_id}/shared-steps/{shared_step_id}"): {"revision": 1},
}


def test_every_project_route_turns_outsiders_away(app: FastAPI, world: World) -> None:
    """Fails when a later slice adds a project route and forgets open_project()."""
    project = world.project("web", boss=Role.ADMIN)
    world.user("eve", superadmin=True)
    headers = world.login("eve")
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if "{project_id}" not in path:
            continue
        url = re.sub(r"{\w+}", "1", path.replace("{project_id}", str(project)))
        for method in methods:
            body = BODIES.get((method, path))
            url += "?format=csv" if path.endswith("/export") else ""
            response = world.client.request(method, url, json=body, headers=headers)
            assert response.status_code != 422, f"add a valid body to BODIES for {method} {path}"
            # The message matters: a missing case or token is also a 404.
            assert response.status_code == 404, (method, path, response.text)
            message = response.json()["error"]["message"]
            assert message == "Project not found.", (method, path, message)
            checked += 1
    assert checked >= 31
    assert world.audit() == []


DEV = "postgresql://tms:p@127.0.0.1:55432/"


@pytest.mark.parametrize(
    ("development", "for_tests", "expected"),
    [
        (DEV + "tms", None, "tms_test"),
        (DEV + "tms", "postgres://u:p@h/my_test", "my_test"),
        (None, "postgres://u:p@h/ci_test", "ci_test"),
        (DEV + "tms", "postgres://u:p@h/latest", None),
        (DEV + "tms", "postgres://u:p@h/contest_prod", None),
        (DEV + "tms", "postgres://u:p@h/test", None),
        (DEV + "tms", "postgres://u:p@h/x_test?dbname=production", None),
        # The development database itself, written the same way and differently.
        (DEV + "dev_test", DEV + "dev_test", None),
        (DEV + "dev_test", "postgres://other@localhost:55432/dev_test?connect_timeout=5", None),
        (DEV + "x?dbname=dev_test", DEV + "dev_test", None),
        (DEV + "d" * 60, None, None),
        (None, None, None),
    ],
)
@pytest.mark.parametrize("worker", [None, "gw1"])
def test_the_tests_only_ever_drop_a_test_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    development: str | None,
    for_tests: str | None,
    expected: str | None,
    worker: str | None,
) -> None:
    lines = {"DATABASE_URL": development, "TEST_DATABASE_URL": for_tests}
    dotenv = tmp_path / ".env"
    dotenv.write_text("".join(f"{k}={v}\n" for k, v in lines.items() if v), encoding="utf-8")
    for name in lines:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
    if worker:
        monkeypatch.setenv("PYTEST_XDIST_WORKER", worker)
    monkeypatch.setitem(DatabaseSettings.model_config, "env_file", dotenv)
    if expected is None:
        with pytest.raises(RuntimeError):
            database_url("")
    else:
        assert make_url(database_url("_x")).database == f"{expected}_x{'_gw1' if worker else ''}"


def test_a_second_process_does_not_drop_the_development_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", DEV + "dev_test_gw1")
    monkeypatch.setenv("TEST_DATABASE_URL", DEV + "dev_test")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw1")
    with pytest.raises(RuntimeError, match="would drop"):
        database_url("")


def test_a_worktree_never_shares_a_database_or_port() -> None:
    script = REPO_ROOT / "scripts" / "init_env.py"
    for_worktree = runpy.run_path(str(script))["for_worktree"]
    main = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    main += "TEST_DATABASE_URL=postgresql://tms:p@h/shared_test\n"
    main += "export TEST_DATABASE_URL = postgresql://tms:p@h/shared_test\n"
    values = dotenv_values(stream=StringIO(for_worktree(main, "s03", 3)))
    assert "TEST_DATABASE_URL" not in values
    assert str(values["DATABASE_URL"]).endswith("/bbm_tms_s03")
    assert (values["BACKEND_PORT"], values["FRONTEND_PORT"]) == ("8003", "5176")


def test_database_urls_from_hosts_use_the_installed_driver() -> None:
    for scheme in ("postgres", "postgresql"):
        url = make_settings(database_url=f"{scheme}://u:p@h/d").database_url
        assert url == "postgresql+psycopg://u:p@h/d"
