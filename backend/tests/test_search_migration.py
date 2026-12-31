"""Migration s03 on a database that is in use, and by an owner without special rights."""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from tests.conftest import alembic_config, database_url
from tms.core.db import create_database
from tms.features.cases.schemas import Step
from tms.features.cases.service import search_columns

TITLES = [
    "Restablecer la contraseña",
    "Restablecer la contrasen\u0303a",
    "Straße \ufb01nden, \uff37\uff29\uff24\uff25 İstanbul",
    "add/remove <b>bold</b> v2.1 me@example.com",
    "100% & more | \\ ' \" :*",
    "ﷺ" * 200,
    "🙂",
]


def content(number: int) -> dict[str, Any]:
    title = TITLES[number % len(TITLES)]
    steps = [
        {"action": f"Abre número {number}", "data": "a\tb", "expected": title},
        {"action": "Ok", "data": "", "expected": ""},
    ]
    return {"title": title, "preconditions": f"Señal {number}\nline", "steps": steps[: number % 3]}


def fill(engine: Engine, count: int) -> None:
    """Cases as S02 stored them. The third version of each is the current one."""
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO projects (name, slug) VALUES ('P', 'p')"))
        connection.execute(
            text(
                "INSERT INTO test_cases (project_id, key_code, title, priority, kind, status,"
                " is_archived, current_version, revision, created_by_ref, updated_by_ref)"
                " SELECT (SELECT id FROM projects), 'TC-' || :n, :title, 'low', 'manual', 'draft',"
                " :n % 5 = 0, 3, 7, 'user:1', 'user:1'"
            ),
            [{"n": number, "title": content(number)["title"]} for number in range(count)],
        )
        versions = [
            {"key": f"TC-{number}", "version": version, "title": shown["title"]}
            | {"pre": shown["preconditions"], "steps": json.dumps(shown["steps"])}
            for number in range(count)
            for version in (1, 2, 3)
            for shown in [content(number if version == 3 else number + 1)]
        ]
        connection.execute(
            text(
                "INSERT INTO test_case_versions (project_id, test_case_id, version, title,"
                " preconditions, steps_json, created_by_ref) SELECT project_id, id, :version,"
                " :title, :pre, CAST(:steps AS jsonb), 'user:1' FROM test_cases"
                " WHERE key_code = :key"
            ),
            versions,
        )


def rows(engine: Engine, query: str) -> list[Any]:
    with engine.connect() as connection:
        return list(connection.execute(text(query)).all())


KEPT = (
    "SELECT id, key_code, title, is_archived, current_version, revision, updated_at, updated_by_ref"
    " FROM test_cases ORDER BY id"
)


def test_existing_cases_can_be_found_after_the_upgrade() -> None:
    url = database_url("_migrations")
    create_database(url, replace=True)
    config = alembic_config(url)
    command.upgrade(config, "s02")
    engine = create_engine(url)
    fill(engine, 1203)  # More than two batches.
    before = rows(engine, KEPT)

    command.upgrade(config, "s03")
    assert rows(engine, KEPT) == before
    stored = rows(engine, "SELECT search_title, search_body FROM test_cases ORDER BY id")
    for number, row in enumerate(stored):
        shown = content(number)
        steps = [Step(**step) for step in shown["steps"]]
        expected = search_columns(shown["title"], shown["preconditions"], steps)
        assert row._asdict() == expected
    found = "SELECT count(*) FROM test_cases WHERE search_vector @@ to_tsquery('simple', '{}')"
    assert rows(engine, found.format("contrasena"))[0][0] >= 1203 // 7 * 2
    assert rows(engine, found.format("tc & 1202"))[0][0] == 1

    command.downgrade(config, "s02")
    assert rows(engine, KEPT) == before
    assert rows(engine, "SELECT count(*) FROM test_case_versions")[0][0] == 3609
    command.upgrade(config, "s03")
    again = rows(engine, "SELECT search_title, search_body FROM test_cases ORDER BY id")
    assert again == stored
    engine.dispose()


@pytest.fixture
def ordinary_owner() -> Iterator[str]:
    """A database whose owner is no superuser, as on Neon. Yields its URL, acting as the owner."""
    url = database_url("_owned")
    name = make_url(url).database
    role = f"{name}_owner"
    create_database(url, replace=True)
    admin = create_engine(
        make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT", pool_size=1
    )
    with admin.connect() as connection:
        connection.execute(text(f'DROP ROLE IF EXISTS "{role}"'))
        connection.execute(text(f'CREATE ROLE "{role}" NOSUPERUSER NOLOGIN'))
        connection.execute(text(f'ALTER DATABASE "{name}" OWNER TO "{role}"'))
    try:
        as_owner = make_url(url).update_query_dict({"options": f"-c role={role}"})
        yield as_owner.render_as_string(hide_password=False)
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
            connection.execute(text(f'DROP ROLE "{role}"'))
        admin.dispose()


@pytest.mark.parametrize("already_there", [False, True])
def test_the_migration_needs_no_superuser(ordinary_owner: str, already_there: bool) -> None:
    """Also if somebody else made the extension before. Then only they may drop it."""
    if already_there:
        admin = create_engine(database_url("_owned"))
        with admin.begin() as connection:
            connection.execute(text("CREATE EXTENSION pg_trgm"))
        admin.dispose()
    engine = create_engine(ordinary_owner)
    is_super = "SELECT rolsuper FROM pg_roles WHERE rolname = current_user"
    assert rows(engine, is_super) == [(False,)]
    config = alembic_config(ordinary_owner)
    command.upgrade(config, "head")
    command.check(config)
    assert rows(engine, "SELECT word_similarity('abc', 'abc')") == [(1.0,)]
    command.downgrade(config, "s02")
    # The extension may be in use for something else.
    assert rows(engine, "SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'") == [(1,)]
    command.upgrade(config, "head")
    engine.dispose()
