import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, event, select, text
from sqlalchemy.engine import URL, make_url

from tms.access import Role
from tms.core.audit import AuditLog
from tms.core.config import REPO_ROOT, Settings, psycopg_url
from tms.core.db import Base, Database, create_database
from tms.features.accounts.models import User
from tms.features.projects.models import Project, ProjectMember
from tms.main import create_app

BACKEND = Path(__file__).resolve().parent.parent
PASSWORD = "correct horse battery"
# The app checks it as any other, but with the least work: nearly every test signs in four people.
PASSWORD_HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)


def alembic_config(url: str) -> Config:
    config = Config(BACKEND / "alembic.ini")
    config.attributes["url"] = url
    return config


class DatabaseSettings(BaseSettings):
    """Both URLs, from the environment or .env. CI sets only the one for tests."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_ignore_empty=True, extra="ignore"
    )

    database_url: str | None = None
    test_database_url: str | None = None


def database_name(url: URL) -> str:
    """The database a connection really opens: `?dbname=` wins over the path."""
    return str(url.query.get("dbname") or url.database or url.username or "")


def database_url(suffix: str) -> str:
    """The tests drop and recreate this database, so be strict about which one."""
    settings = DatabaseSettings()
    development = make_url(psycopg_url(settings.database_url)) if settings.database_url else None
    if settings.test_database_url:
        base = make_url(psycopg_url(settings.test_database_url))
        if "dbname" in base.query or not (base.database or "").endswith("_test"):
            raise RuntimeError("TEST_DATABASE_URL must name a database that ends in _test")
    elif development:
        base = development.difference_update_query(["dbname"])
        base = base.set(database=f"{database_name(development)}_test")
    else:
        raise RuntimeError("Set DATABASE_URL or TEST_DATABASE_URL")
    # Tests that run side by side each have their own.
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    names = [f"{base.database}{suffix}", *([f"{base.database}{suffix}_{worker}"] if worker else [])]
    name = names[-1]
    # Compare names only. One server can be written in many ways, so the same
    # name counts as the same database wherever it seems to be.
    if development and database_name(development) in names:
        raise RuntimeError("The tests would drop the database in DATABASE_URL")
    if len(name.encode()) > 63:
        raise RuntimeError("PostgreSQL would cut this test database name short")
    return base.set(database=name).render_as_string(hide_password=False)


def make_settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "database_url": database_url(""),
        "auth_secret": "test-secret-that-is-long-enough-for-hs256",
        "cors_origins": ["http://localhost:5173"],
        "pages_hostname": "bbm-tms.pages.dev",
        "max_body_bytes": 64 * 1024,
        "access_token_minutes": 60,
    }
    return Settings.model_validate(values | changes)


@pytest.fixture(scope="session")
def settings() -> Settings:
    settings = make_settings()
    create_database(settings.database_url, replace=True)
    command.upgrade(alembic_config(settings.database_url), "head")
    return settings


@pytest.fixture(scope="session")
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture(scope="session")
def running_client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def database(app: FastAPI) -> Database:
    """A clean database for each test."""
    database: Database = app.state.database
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with database.engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    return database


@pytest.fixture
def client(running_client: TestClient, database: Database) -> TestClient:
    return running_client


@dataclass
class World:
    """Builds test data directly, so a test only calls the API it is about."""

    client: TestClient
    database: Database

    def user(self, name: str, *, superadmin: bool = False) -> int:
        with self.database.transaction() as session:
            user = User(
                email=f"{name}@example.com",
                name=name.title(),
                password_hash=PASSWORD_HASH,
                is_superadmin=superadmin,
            )
            session.add(user)
            session.flush()
            return user.id

    def project(self, slug: str, **members: Role) -> int:
        """Create a project. Members are created too, unless they exist already."""
        with self.database.transaction() as session:
            project = Project(name=slug.title(), slug=slug)
            session.add(project)
            session.flush()
            project_id = project.id
        for name, role in members.items():
            with self.database.transaction() as session:
                user_id = session.scalar(select(User.id).where(User.email == f"{name}@example.com"))
            user_id = user_id or self.user(name)
            with self.database.transaction() as session:
                session.add(ProjectMember(project_id=project_id, user_id=user_id, role=role.value))
        return project_id

    def login(self, name: str) -> dict[str, str]:
        response = self.client.post(
            "/api/v1/auth/login", json={"email": f"{name}@example.com", "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def audit(self) -> list[AuditLog]:
        with self.database.transaction() as session:
            return list(session.scalars(select(AuditLog).order_by(AuditLog.id)))


@contextmanager
def after_statement(number: int, change: Callable[[], object]) -> Iterator[Callable[[], bool]]:
    """Runs `change` when the code under test has run `number` SQL statements.

    That is exactly the moment another request can get in between, without luck.
    Yields whether it happened: run it for 1, 2, 3 and so on until it did not.
    """
    count = 0

    def note(*_: object) -> None:
        nonlocal count
        count += 1
        if count == number:  # The statements of `change` itself only count further.
            change()

    event.listen(Engine, "after_cursor_execute", note)
    try:
        yield lambda: count >= number
    finally:
        event.remove(Engine, "after_cursor_execute", note)


@contextmanager
def serving(settings: Settings) -> Iterator[str]:
    """The real app on a real port. Yields the address of its MCP server."""
    server = uvicorn.Server(uvicorn.Config(create_app(settings), port=0, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        server.should_exit = True
        thread.join(15)


@pytest.fixture
def world(client: TestClient, database: Database) -> World:
    return World(client, database)


class Shop:
    """The project of the spec's examples, and calls to its test cases by name."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.id = world.project(
            "web-shop",
            boss=Role.ADMIN,
            leo=Role.QA_LEAD,
            mia=Role.QA_ENGINEER,
            sam=Role.VIEWER,
        )
        self.project_url = f"/api/v1/projects/{self.id}"
        self.url = f"{self.project_url}/test-cases"
        self.headers = {name: world.login(name) for name in ("boss", "leo", "mia", "sam")}

    def url_of(self, path: str) -> str:
        return self.project_url + path[3:] if path.startswith("/../") else self.url + path

    def call(
        self, name: str, method: str, path: str = "", body: object = None, status: int = 200
    ) -> Any:
        response = self.world.client.request(
            method, self.url_of(path), json=body, headers=self.headers[name]
        )
        assert response.status_code == status, response.text
        return response.json() if response.content else None

    def tags(
        self, name: str, method: str = "GET", path: str = "", body: object = None, status: int = 200
    ) -> Any:
        return self.call(name, method, f"/../tags{path}", body, status)

    def create(self, name: str = "mia", **fields: object) -> Any:
        return self.call(name, "POST", body={"title": "Pay"} | fields, status=201)

    def error(self, name: str, method: str, path: str, body: object, status: int) -> Any:
        return self.call(name, method, path, body, status)["error"]

    def actions(self) -> list[str]:
        return [row.action.removeprefix("test_case.") for row in self.world.audit()]


@pytest.fixture
def shop(world: World) -> Shop:
    return Shop(world)


def wait_until_blocked(shop: Shop) -> None:
    """Until one of our connections waits for a lock that another one holds."""
    query = text(
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with shop.world.database.transaction() as session:
            if session.scalar(query):
                return
        time.sleep(0.02)
    raise AssertionError("The second transaction did not wait for the first")
