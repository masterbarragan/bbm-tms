import sys

import pytest
from sqlalchemy import select, text

from tests.conftest import PASSWORD, World
from tms import __main__ as command_line
from tms import sample_data
from tms.access import Role
from tms.core.errors import Conflict, Forbidden
from tms.features.accounts.models import User
from tms.features.accounts.schemas import UserCreate

ROOT = UserCreate(email="root@example.com", name="Root", password=PASSWORD)


def seed(world: World) -> list[str]:
    with world.database.transaction() as session:
        return sample_data.seed(session, ROOT)


def counts(world: World) -> dict[str, int]:
    with world.database.transaction() as session:
        return sample_data.count_rows(session)


def test_seeding_gives_people_who_can_sign_in_with_different_roles(world: World) -> None:
    assert len(seed(world)) == 10
    listed = {
        name: {
            project["slug"]: project["role"]
            for project in world.client.get("/api/v1/projects", headers=world.login(name)).json()
        }
        for name in ("root", "ana", "sam", "olga")
    }
    assert listed == {
        "root": {"mobile-app": "admin", "web-shop": "admin"},
        "ana": {"mobile-app": "viewer", "web-shop": "admin"},
        "sam": {"web-shop": "viewer"},
        "olga": {},
    }


def test_seeding_again_adds_only_what_is_missing(world: World) -> None:
    world.project("own", ana=Role.ADMIN)
    assert "user ana@example.com" not in seed(world)
    before = counts(world)
    assert seed(world) == []
    assert counts(world) == before
    assert before["projects"] == 3


def sample_keys(world: World, name: str, slug: str) -> tuple[list[str], list[str]]:
    """Keys in the normal list and in the archive."""
    headers = world.login(name)
    projects = world.client.get("/api/v1/projects", headers=headers).json()
    project = next(item["id"] for item in projects if item["slug"] == slug)
    url = f"/api/v1/projects/{project}/test-cases"
    lists = [
        world.client.get(f"{url}?archived={archived}", headers=headers).json()["items"]
        for archived in ("false", "true")
    ]
    return [case["key"] for case in lists[0]], [case["key"] for case in lists[1]]


def test_the_sample_projects_have_cases_with_history(world: World) -> None:
    seed(world)
    web, archived = sample_keys(world, "mia", "web-shop")
    assert (len(web), len(archived)) == (11, 1)
    assert "SHOP-T101" in web
    assert sample_keys(world, "mia", "mobile-app") == (["TC-3", "TC-2", "TC-1"], [])
    assert "TC-1" in web
    with world.database.transaction() as session:
        versions = session.execute(
            text("SELECT current_version, count(*) FROM test_cases GROUP BY 1 ORDER BY 1")
        ).all()
    assert [tuple(row) for row in versions] == [(1, 13), (2, 1), (3, 1)]


def test_sample_projects_without_cases_get_them_whoever_is_left(world: World) -> None:
    """Projects seeded before there were cases, whose members changed since."""
    seed(world)
    with world.database.transaction() as session:
        session.execute(text("DELETE FROM test_case_versions"))
        session.execute(text("DELETE FROM test_cases"))
        session.execute(text("UPDATE projects SET last_case_number = 0"))
        session.execute(text("DELETE FROM audit_logs"))
        # Leo left both projects and Mia may only read.
        leo = "(SELECT id FROM users WHERE email = 'leo@example.com')"
        mia = "(SELECT id FROM users WHERE email = 'mia@example.com')"
        session.execute(text(f"DELETE FROM project_members WHERE user_id = {leo}"))
        session.execute(text(f"UPDATE project_members SET role = 'viewer' WHERE user_id = {mia}"))
    assert seed(world) == ["12 test cases in Web shop", "3 test cases in Mobile app"]
    assert len(sample_keys(world, "mia", "web-shop")[0]) == 11
    assert seed(world) == []


def test_seeding_skips_cases_when_nobody_may_write_them(world: World) -> None:
    seed(world)
    with world.database.transaction() as session:
        session.execute(text("DELETE FROM test_case_versions"))
        session.execute(text("DELETE FROM test_cases"))
        session.execute(text("UPDATE project_members SET role = 'viewer'"))
    assert seed(world) == []


def test_seeding_needs_a_real_superadmin(world: World) -> None:
    world.user("root")
    with pytest.raises(Conflict):
        seed(world)
    assert counts(world)["users"] == 1


def test_clearing_leaves_only_the_superadmin(world: World) -> None:
    seed(world)
    old_session = world.login("root")
    with world.database.transaction() as session:
        sample_data.clear(session, ROOT)
        assert session.scalars(select(User.email)).all() == ["root@example.com"]

    # The audit log is cleared too, then records the new superadmin.
    left = {table: count for table, count in counts(world).items() if count}
    assert left == {"users": 1, "audit_logs": 1}
    assert world.client.get("/api/v1/auth/me", headers=old_session).status_code == 401
    assert world.client.get("/api/v1/auth/me", headers=world.login("root")).status_code == 200


def test_seeding_works_when_the_superadmin_is_a_sample_person(world: World) -> None:
    ana = UserCreate(email="Ana@Example.com", name="Ana", password=PASSWORD)
    with world.database.transaction() as session:
        assert "project Web shop" in sample_data.seed(session, ana)
    listed = world.client.get("/api/v1/projects", headers=world.login("ana")).json()
    assert [project["role"] for project in listed] == ["admin", "admin"]


@pytest.fixture
def run_clear(world: World, monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """The command against the test database, which in CI is on another machine."""
    seed(world)
    url = world.database.engine.url.render_as_string(hide_password=False)
    monkeypatch.setattr(command_line, "get_settings", lambda: type("S", (), {"database_url": url}))
    monkeypatch.setattr(command_line, "superadmin_from_settings", lambda: ROOT)
    monkeypatch.setattr(sample_data, "require_local", lambda url: None)
    monkeypatch.setattr(sample_data, "server_address", lambda session: "127.0.0.1")
    monkeypatch.setattr(sys, "argv", ["tms", "clear"])
    return monkeypatch


@pytest.mark.parametrize("answer", ["", "yes", "bbm_tms", None])
def test_clear_deletes_nothing_without_the_right_name(
    world: World, run_clear: pytest.MonkeyPatch, answer: str | None
) -> None:
    def reply(prompt: str) -> str:
        if answer is None:
            raise EOFError
        return answer

    run_clear.setattr("builtins.input", reply)
    before = counts(world)
    with pytest.raises(SystemExit, match="Nothing was deleted"):
        command_line.main()
    assert counts(world) == before


def test_clear_shows_the_real_name_and_deletes_after_it_is_typed(
    world: World, run_clear: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    name = world.database.engine.url.database or ""
    run_clear.setattr("builtins.input", lambda prompt: name)
    command_line.main()
    assert f"database {name} will be deleted" in capsys.readouterr().out
    assert counts(world)["projects"] == 0


@pytest.mark.parametrize("command", ["clear", "seed"])
@pytest.mark.parametrize("address", ["10.0.0.5", ""])
def test_a_connection_to_another_machine_is_refused(
    world: World, run_clear: pytest.MonkeyPatch, command: str, address: str
) -> None:
    run_clear.setattr(sample_data, "server_address", lambda session: address)
    run_clear.setattr(sys, "argv", ["tms", command])
    run_clear.setattr("builtins.input", lambda prompt: world.database.engine.url.database)
    before = counts(world)
    with pytest.raises(SystemExit, match="another machine"):
        command_line.main()
    assert counts(world) == before


def test_the_address_comes_from_the_open_connection(world: World) -> None:
    with world.database.transaction() as session:
        raw = session.connection().connection.driver_connection
        assert raw is not None
        assert sample_data.server_address(session) == raw.info.hostaddr != ""


@pytest.mark.parametrize("command", ["clear", "seed"])
def test_the_commands_check_the_url_before_connecting(
    monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    url = "postgresql+psycopg://tms:x@db.example.com/tms"
    monkeypatch.setattr(command_line, "get_settings", lambda: type("S", (), {"database_url": url}))
    monkeypatch.setattr(command_line, "Database", lambda url: pytest.fail("It connected"))
    monkeypatch.setattr(sys, "argv", ["tms", command])
    with pytest.raises(SystemExit, match="on this machine"):
        command_line.main()


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://tms:x@ep-cool-name.eu-central-1.aws.neon.tech/tms",
        "postgresql://tms:x@localhost/tms?host=ep-cool-name.neon.tech",
        "postgresql://tms:x@localhost/tms?hostaddr=10.0.0.5",
        "postgresql://tms:x@localhost.example.com/tms",
        "postgresql:///tms",
    ],
)
def test_a_database_elsewhere_is_refused(url: str) -> None:
    with pytest.raises(Forbidden):
        sample_data.require_local(url)


@pytest.mark.parametrize("host", ["localhost:55432", "127.0.0.1", "[::1]:5432"])
def test_a_local_database_is_accepted(host: str) -> None:
    sample_data.require_local(f"postgresql+psycopg://tms:x@{host}/tms")
