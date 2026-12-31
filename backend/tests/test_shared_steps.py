"""Slice S04: steps that are written once and used in many cases."""

import gc
import json
import threading
import time
import tracemalloc
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote

import psycopg
import pytest
from alembic import command
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from tests.conftest import (
    Shop,
    after_statement,
    alembic_config,
    database_url,
    wait_until_blocked,
)
from tests.many_cases import add_many_cases
from tests.test_mcp import make_token
from tms.access import Role, UserPrincipal
from tms.core import audit
from tms.core.db import create_database
from tms.core.errors import AppError
from tms.features.accounts.models import User
from tms.features.cases import service as cases
from tms.features.cases.schemas import CaseCreate, CaseUpdate
from tms.features.projects import service as projects
from tms.features.shared_steps import service as shared_steps
from tms.features.shared_steps.schemas import SharedStepUpdate


def step(action: str, data: str = "", expected: str = "") -> dict[str, str]:
    return {"action": action, "data": data, "expected": expected}


SIGN_IN = [step("Open the shop"), step("Select Sign in", "", "It asks"), step("Enter the password")]
CHANGED = [SIGN_IN[0], step("Select Log in", "", "It asks"), SIGN_IN[2]]


def shared(
    shop: Shop,
    name: str,
    method: str = "GET",
    path: str = "",
    body: object = None,
    status: int = 200,
) -> Any:
    return shop.call(name, method, f"/../shared-steps{path}", body, status)


def make(shop: Shop, name: str = "Sign in", steps: object = None, who: str = "mia") -> Any:
    return shared(shop, who, "POST", "", {"name": name, "steps": steps or SIGN_IN}, 201)


def use(made: Any) -> dict[str, int]:
    return {"shared_step_id": made["id"]}


def filled(made: Any, steps: object = None) -> dict[str, Any]:
    """As a case shows it."""
    return {
        "shared_step_id": made["id"],
        "name": made["name"],
        "steps": steps or made["steps"],
    }


def edit(shop: Shop, made: Any, status: int = 200, who: str = "mia", **fields: object) -> Any:
    body = {"revision": made["revision"]} | fields
    return shared(shop, who, "PATCH", f"/{made['id']}", body, status)


def principal(shop: Shop, name: str) -> UserPrincipal:
    with shop.world.database.transaction() as session:
        return UserPrincipal(session.query(User).filter_by(name=name.title()).one())


def found(shop: Shop, q: str) -> list[str]:
    return [item["key"] for item in shop.call("sam", "GET", f"/search?q={quote(q)}")["items"]]


def names(shop: Shop, query: str = "") -> list[str]:
    return [item["name"] for item in shared(shop, "sam", path=query)["items"]]


def check_cases(shop: Shop) -> None:
    """The current version of every case says what the library says, and so does the search."""
    with shop.world.database.transaction() as session:
        behind = session.execute(
            text(
                "SELECT c.key_code FROM test_cases c JOIN test_case_versions v"
                " ON v.test_case_id = c.id AND v.version = c.current_version"
                " CROSS JOIN jsonb_array_elements(v.steps_json) e"
                " LEFT JOIN shared_steps s ON s.id = (e ->> 'shared_step_id')::bigint"
                " WHERE e ? 'shared_step_id' AND e -> 'steps' IS DISTINCT FROM s.steps_json"
            )
        ).all()
        assert behind == []
        rows = session.execute(
            text(
                "SELECT c.search_body, c.revision, v.preconditions, v.steps_json, (SELECT count(*)"
                " FROM audit_logs WHERE entity_type = 'test_case' AND entity_id = c.id::text)"
                " FROM test_cases c JOIN test_case_versions v"
                " ON v.test_case_id = c.id AND v.version = c.current_version"
            )
        ).all()
        for body, revision, preconditions, stored, logged in rows:
            expected = cases.search_columns("", preconditions, cases.all_steps(stored))
            assert body == expected["search_body"]
            assert revision == logged


# AC1


def test_a_new_shared_step_is_in_the_library_and_not_used_yet(shop: Shop) -> None:
    made = make(shop, "  Sign in as\na customer ")
    assert made | {"created_at": "", "updated_at": ""} == {
        "id": made["id"],
        "name": "Sign in as a customer",
        "steps": SIGN_IN,
        "step_count": 3,
        "case_count": 0,
        "was_used": False,
        "is_archived": False,
        "revision": 1,
        "created_by": "Mia",
        "created_at": "",
        "updated_by": "Mia",
        "updated_at": "",
    }
    page = shared(shop, "sam")
    assert (page["total"], page["next_cursor"]) == (1, None)
    row = {name: value for name, value in made.items() if name not in ("steps", "was_used")}
    assert page["items"] == [row]
    assert shared(shop, "sam", path=f"/{made['id']}") == made


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"name": "  "}, "name"),
        ({"name": "x" * 201}, "name"),
        ({"name": None}, "name"),
        ({"steps": []}, "steps"),
        ({"steps": [step("Go")] * 51}, "steps"),
        ({"steps": [step("Go"), step(" ")]}, "steps.1.action"),
        ({"steps": [{"action": "Go", "expect": "x"}]}, "steps.0.expect"),
        ({"steps": [{"shared_step_id": 1}]}, "steps.0.action"),
        ({"nme": "x"}, "nme"),
    ],
)
def test_a_field_that_breaks_its_rules_is_named(
    shop: Shop, change: dict[str, object], field: str
) -> None:
    made = make(shop)
    fresh = {"name": "New", "steps": SIGN_IN} | change
    for method, path, body in (
        ("POST", "", fresh),
        ("PATCH", f"/{made['id']}", {"revision": 1} | change),
    ):
        error = shared(shop, "mia", method, path, body, 422)["error"]
        assert field in [detail["field"] for detail in error["details"]], method
    assert names(shop) == ["Sign in"]


def test_a_name_is_used_once_in_a_project_also_in_the_archive(shop: Shop) -> None:
    first, second = make(shop, "Sign in"), make(shop, "Sign out")
    shared(shop, "mia", "POST", f"/{first['id']}/archive")
    body = {"name": "Sign in", "steps": SIGN_IN}
    for error in (
        shared(shop, "mia", "POST", "", body, 409)["error"],
        edit(shop, second, 409, name="Sign in")["error"],
    ):
        assert error["code"] == "conflict"
        assert error["details"] == [{"field": "name", "message": error["message"]}]
    other = shop.world.project("other", mia=Role.ADMIN)
    url = f"/api/v1/projects/{other}/shared-steps"
    same = shop.world.client.post(url, json=body, headers=shop.headers["mia"])
    assert same.status_code == 201


# AC2, AC15 for the API


def test_a_case_shows_the_steps_in_full_where_they_were_put(shop: Shop) -> None:
    made = make(shop)
    first, last = step("First"), step("Last")
    case = shop.create(steps=[first, use(made), last])
    assert case["steps"] == [first, filled(made), last]
    assert shop.call("sam", "GET", "/TC-1") == case
    assert shop.call("sam", "GET", "/TC-1/versions/1")["steps"] == case["steps"]
    # The same one twice, and moved.
    steps = [use(made), first, use(made)]
    moved = shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "steps": steps})
    assert (moved["version"], moved["steps"]) == (2, [filled(made), first, filled(made)])
    listed = shared(shop, "sam", path=f"/{made['id']}")
    assert (listed["case_count"], listed["was_used"]) == (1, True)


def test_a_case_can_be_sent_back_as_it_was_read_and_only_the_id_counts(shop: Shop) -> None:
    made = make(shop)
    case = shop.create(steps=[step("First"), use(made)])
    same = shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "steps": case["steps"]})
    assert same == case
    typed = {"shared_step_id": made["id"], "name": 7, "steps": [step("Mine")], "action": "Mine"}
    sent = {"revision": 1, "steps": [step("First"), typed]}
    assert shop.call("mia", "PATCH", "/TC-1", sent) == case
    assert shop.actions() == ["shared_step.create", "create"]


@pytest.mark.parametrize(
    ("entry", "field"),
    [
        ({"shared_step_id": None}, "steps.1.shared_step_id"),
        ({"shared_step_id": "x"}, "steps.1.shared_step_id"),
        ({"shared_step_id": 1, "expect": "x"}, "steps.1.expect"),
        ({"action": ""}, "steps.1.action"),
        ("text", "steps.1"),
    ],
)
def test_a_mistake_in_an_entry_is_named_once(shop: Shop, entry: object, field: str) -> None:
    error = shop.error("mia", "POST", "", {"title": "Pay", "steps": [step("Go"), entry]}, 422)
    assert [detail["field"] for detail in error["details"]] == [field]


# AC3, AC4


def test_one_edit_makes_a_new_version_of_every_case_that_uses_it(shop: Shop) -> None:
    made = make(shop)
    shop.create(steps=[step("Before"), use(made)], preconditions="A customer")
    shop.create(steps=[use(made)])
    for revision in (1, 2, 3):
        shop.call("leo", "PATCH", "/TC-2", {"revision": revision, "title": f"Pay {revision}"})
    untouched = shop.create("leo", steps=[step("Select Sign in")])
    old = shop.call("sam", "GET", "/TC-1/versions/1")

    done = edit(shop, made, steps=CHANGED)
    assert (done["updated_cases"], done["case_count"], done["revision"]) == (2, 2, 2)
    first = shop.call("sam", "GET", "/TC-1")
    second = shop.call("sam", "GET", "/TC-2")
    assert (first["version"], second["version"]) == (2, 5)
    assert (first["revision"], first["updated_by"]) == (2, "Mia")
    assert first["steps"] == [step("Before"), filled(made, CHANGED)]
    assert (second["steps"], second["title"]) == ([filled(made, CHANGED)], "Pay 3")
    history = shop.call("sam", "GET", "/TC-2/versions")
    assert [(row["version"], row["created_by"]) for row in history[:2]] == [(5, "Mia"), (4, "Leo")]
    assert shop.call("sam", "GET", "/TC-1/versions/2")["preconditions"] == "A customer"
    # AC4: the version from before still says what it said.
    assert shop.call("sam", "GET", "/TC-1/versions/1") == old
    assert old["steps"][1]["steps"] == SIGN_IN
    assert shop.call("sam", "GET", "/TC-3") == untouched
    check_cases(shop)


def test_a_case_that_no_longer_uses_it_stays_as_it_is(shop: Shop) -> None:
    made = make(shop)
    shop.create(steps=[use(made)])
    case = shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "steps": [step("Own")]})
    assert edit(shop, made, steps=CHANGED)["updated_cases"] == 0
    assert shop.call("sam", "GET", "/TC-1") == case


def test_search_finds_the_text_of_shared_steps_and_follows_an_edit(shop: Shop) -> None:
    made = make(shop, steps=[step("Press the turquoise button")])
    shop.create(title="Buy", steps=[use(made)])
    assert found(shop, "turquoise") == ["TC-1"]
    edit(shop, made, steps=[step("Press the crimson button")])
    assert (found(shop, "turquoise"), found(shop, "crimson")) == ([], ["TC-1"])
    shop.call("mia", "PATCH", "/TC-1", {"revision": 2, "preconditions": "Ready"})
    assert found(shop, "crimson") == ["TC-1"]


def test_sending_the_same_again_writes_nothing(shop: Shop) -> None:
    made = make(shop)
    case = shop.create(steps=[use(made)])
    done = edit(shop, made, name=" Sign in ", steps=SIGN_IN)
    assert (done["revision"], done["updated_cases"]) == (1, 0)
    assert shop.call("sam", "GET", "/TC-1") == case
    assert len(shop.world.audit()) == 2


# AC5


def test_a_rename_shows_everywhere_without_new_versions(shop: Shop) -> None:
    made = make(shop)
    shop.create(steps=[use(made)])
    shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "title": "New"})
    before = shop.call("sam", "GET", "/TC-1")
    renamed = edit(shop, made, name="Log in")
    assert (renamed["updated_cases"], renamed["revision"]) == (0, 2)
    now = shop.call("sam", "GET", "/TC-1")
    assert now == before | {"steps": [filled(renamed)]}
    old = shop.call("sam", "GET", "/TC-1/versions/1")["steps"]
    assert old == [filled(renamed)]
    assert now["steps"][0]["name"] == "Log in"
    row = shop.world.audit()[-1]
    assert (row.action, row.changes_json) == (
        "shared_step.update",
        {"name": {"from": "Sign in", "to": "Log in"}},
    )


# AC6


def test_one_case_that_would_be_too_long_stops_the_whole_edit(shop: Shop) -> None:
    made = make(shop, steps=[step("One")])
    shop.create(steps=[use(made)])
    long = [step(f"Step {number}") for number in range(98)]
    for _ in range(12):
        shop.create(steps=[*long, use(made)])
    assert edit(shop, made, steps=[step("One"), step("Two")])["updated_cases"] == 13
    made = shared(shop, "sam", path=f"/{made['id']}")
    logged = len(shop.world.audit())
    before = [shop.call("sam", "GET", f"/TC-{number}") for number in (1, 2, 13)]

    three = [step("One"), step("Two"), step("Three")]
    error = edit(shop, made, 409, name="Other", steps=three)["error"]
    assert error["code"] == "conflict"
    named = ", ".join(f"TC-{number}" for number in range(2, 12))
    assert f"{named} and 2 more would have more than 100 steps" in error["message"]
    assert "TC-1," not in error["message"]
    assert [shop.call("sam", "GET", f"/TC-{number}") for number in (1, 2, 13)] == before
    assert shared(shop, "sam", path=f"/{made['id']}") == made
    assert len(shop.world.audit()) == logged


def test_a_case_counts_the_steps_inside_shared_steps(shop: Shop) -> None:
    fifty = make(shop, steps=[step(f"Step {number}") for number in range(50)])
    assert len(shop.create(steps=[use(fifty), use(fifty)])["steps"]) == 2
    sent = {"title": "Pay", "steps": [use(fifty), step("One more"), use(fifty)]}
    for method, path, body in (
        ("POST", "", sent),
        ("PATCH", "/TC-1", {"revision": 1, "steps": sent["steps"]}),
    ):
        error = shop.error("mia", method, path, body, 409)
        assert (error["code"], "101 steps" in error["message"]) == ("conflict", True)
    assert shop.actions() == ["shared_step.create", "create"]


# AC7


def test_where_it_is_used_names_current_and_archived_cases(shop: Shop) -> None:
    made, other = make(shop), make(shop, "Other")
    path = f"/{made['id']}/cases"
    empty = {"items": [], "total": 0, "next_cursor": None}
    assert shared(shop, "sam", path=path) == empty
    for title in ("One", "Two", "Three", "Four"):
        shop.create(title=title, steps=[use(made)])
    shop.create(title="Unrelated", steps=[use(other)])
    shop.call("mia", "PATCH", "/TC-4", {"revision": 1, "steps": []})  # Used it before.
    shop.call("mia", "POST", "/TC-2/archive")
    page = shared(shop, "sam", path=f"{path}?limit=2")
    assert (page["total"], page["items"]) == (
        3,
        [
            {"key": "TC-3", "title": "Three", "is_archived": False},
            {"key": "TC-2", "title": "Two", "is_archived": True},
        ],
    )
    rest = shared(shop, "sam", path=f"{path}?limit=2&cursor={page['next_cursor']}")
    assert ([item["key"] for item in rest["items"]], rest["next_cursor"]) == (["TC-1"], None)
    assert shared(shop, "sam", path=f"/{made['id']}")["case_count"] == 3
    # An edit reaches the archived one too, so restoring it brings no old text back.
    assert edit(shop, made, steps=CHANGED)["updated_cases"] == 3
    restored = shop.call("mia", "POST", "/TC-2/restore")
    assert (restored["steps"], restored["version"]) == ([filled(made, CHANGED)], 2)


# AC8


def test_only_a_shared_step_that_was_never_used_can_be_deleted(shop: Shop) -> None:
    unused, used, before = make(shop, "Unused"), make(shop, "Used"), make(shop, "Before")
    shop.create(steps=[use(used), use(before)])
    shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "steps": [use(used)]})
    shared(shop, "leo", "DELETE", f"/{unused['id']}", status=204)
    for made in (used, before):
        error = shared(shop, "leo", "DELETE", f"/{made['id']}", status=409)["error"]
        assert (error["code"], "Archive it instead" in error["message"]) == ("conflict", True)
    assert names(shop) == ["Before", "Used"]
    assert shared(shop, "leo", "DELETE", f"/{unused['id']}", status=404)
    assert shop.world.audit()[-1].changes_json == {"name": "Unused"}
    # Deleting the only case that used one frees it.
    lonely = make(shop, "Lonely")
    shop.create(steps=[use(lonely)])
    shop.call("leo", "DELETE", "/TC-2", status=204)
    shared(shop, "leo", "DELETE", f"/{lonely['id']}", status=204)


@pytest.mark.parametrize("role", ["viewer", "qa_engineer", "qa_lead"])
def test_no_token_can_delete_a_shared_step(shop: Shop, role: str) -> None:
    made = make(shop)
    _, token = make_token(shop.world, shop.id, "ci", "ci", role)
    shop.headers["token"] = {"Authorization": f"Bearer {token}"}
    error = shared(shop, "token", "DELETE", f"/{made['id']}", status=403)["error"]
    assert error["code"] == "forbidden"
    assert names(shop) == ["Sign in"]


# AC9


def test_an_archived_shared_step_stays_in_its_cases_but_goes_nowhere_else(shop: Shop) -> None:
    made = make(shop)
    shop.create(steps=[use(made)])
    shop.create()
    for _ in range(2):  # Repeating it changes nothing.
        archived = shared(shop, "mia", "POST", f"/{made['id']}/archive")
        assert (archived["is_archived"], archived["revision"]) == (True, 2)
    assert (names(shop), names(shop, "?archived=true")) == ([], ["Sign in"])
    error = edit(shop, archived, 409, name="New")["error"]
    assert (error["code"], "Restore it" in error["message"]) == ("conflict", True)

    for method, path, body in (
        ("POST", "", {"title": "New", "steps": [use(made)]}),
        ("PATCH", "/TC-2", {"revision": 1, "steps": [step("First"), use(made)]}),
        ("PATCH", "/TC-1", {"revision": 1, "steps": [use(made), use(made)]}),
    ):
        error = shop.error("mia", method, path, body, 409)
        assert (error["code"], "is archived" in error["message"]) == ("conflict", True)
        assert error["details"][0]["field"].endswith(".shared_step_id")
    # The case that has it can still change, and keep or move it.
    body = {"revision": 1, "title": "New", "steps": [step("First"), use(made)]}
    case = shop.call("mia", "PATCH", "/TC-1", body)
    assert case["steps"] == [step("First"), filled(made)]

    for _ in range(2):
        restored = shared(shop, "mia", "POST", f"/{made['id']}/restore")
    assert (restored["is_archived"], restored["revision"]) == (False, 3)
    assert edit(shop, restored, steps=CHANGED)["updated_cases"] == 1
    moves = [action for action in shop.actions() if action.startswith("shared")]
    assert moves == [f"shared_step.{what}" for what in ("create", "archive", "restore", "update")]


# AC11


def test_a_shared_step_of_another_project_does_not_exist_here(shop: Shop) -> None:
    other = shop.world.project("mobile-app", mia=Role.ADMIN)
    url = f"/api/v1/projects/{other}/shared-steps"
    mia = shop.headers["mia"]
    body = {"name": "Theirs", "steps": SIGN_IN}
    theirs = shop.world.client.post(url, json=body, headers=mia).json()
    ours = make(shop)
    shop.create(steps=[use(ours)])
    before = len(shop.world.audit())
    for wrong in (theirs["id"], 999_999, 0, -1):
        sent = [use(ours), {"shared_step_id": wrong}]
        for method, path, data in (
            ("POST", "", {"title": "New", "steps": sent}),
            ("PATCH", "/TC-1", {"revision": 1, "title": "New", "steps": sent}),
        ):
            error = shop.error("mia", method, path, data, 404)
            assert (error["code"], error["message"]) == ("not_found", "Shared step not found.")
            assert error["details"][0]["field"] == "steps.1.shared_step_id"
        calls: list[tuple[str, str, object]] = [
            ("GET", f"/{wrong}", None),
            ("GET", f"/{wrong}/cases", None),
            ("PATCH", f"/{wrong}", {"revision": 1, "name": "Mine"}),
            ("POST", f"/{wrong}/archive", None),
            ("POST", f"/{wrong}/restore", None),
            ("DELETE", f"/{wrong}", None),
        ]
        for method, path, body_ in calls:
            answer = shared(shop, "boss", method, path, body_, 404)
            assert answer["error"]["message"] == "Shared step not found.", (method, path)
    assert len(shop.world.audit()) == before
    assert shop.call("sam", "GET", "/TC-1")["version"] == 1
    assert names(shop) == ["Sign in"]
    assert shop.world.client.get(f"{url}/{theirs['id']}", headers=mia).json() == theirs


# AC12


def test_the_second_edit_of_the_same_revision_is_refused(shop: Shop) -> None:
    made = make(shop)
    shop.create(steps=[use(made)])
    edit(shop, made, who="leo", steps=CHANGED)
    for fields in ({"steps": SIGN_IN[:1]}, {"name": "Mine"}):
        error = edit(shop, made, 409, **fields)["error"]
        assert error["code"] == "stale_revision"
        assert error["message"].startswith("Leo changed this shared step")
    assert shop.call("sam", "GET", "/TC-1")["steps"] == [filled(made, CHANGED)]


def test_a_case_editor_that_was_open_meanwhile_hears_of_the_edit(shop: Shop) -> None:
    made = make(shop)
    case = shop.create(steps=[step("First"), use(made)])
    edit(shop, made, who="leo", steps=CHANGED)
    sent = {"revision": case["revision"], "title": "Mine", "steps": case["steps"]}
    error = shop.error("mia", "PATCH", "/TC-1", sent, 409)
    assert error["code"] == "stale_revision"
    assert error["message"].startswith("Leo changed this test case")
    # On top of it, the old text that she still sends does not come back.
    top = shop.call("mia", "PATCH", "/TC-1", sent | {"revision": 2})
    assert (top["title"], top["steps"]) == ("Mine", [step("First"), filled(made, CHANGED)])


def while_open(shop: Shop, first: Callable[[Session], object], second: Callable[[], Any]) -> Any:
    """What `second` answers when it starts after `first` and before that is committed."""
    with ThreadPoolExecutor(1) as pool:
        with shop.world.database.transaction() as session:
            first(session)
            waiting = pool.submit(second)
            wait_until_blocked(shop)
        return waiting.result(10)


NEW_TEXT = SharedStepUpdate.model_validate({"revision": 1, "steps": CHANGED})


@pytest.mark.parametrize("how", ["title", "put in", "create", "take out", "archive"])
def test_an_edit_waits_for_a_case_that_is_being_saved_and_reaches_it(shop: Shop, how: str) -> None:
    """Its new version is not there yet when the edit starts to look for cases."""
    boss = principal(shop, "boss")
    made = make(shop)
    shop.create(steps=[use(made)])
    shop.create()
    using = {"steps": [step("First"), use(made)]}
    works: dict[str, Callable[[Session], object]] = {
        "title": lambda s: cases.update_case(
            s, boss, shop.id, "TC-1", CaseUpdate(revision=1, title="New")
        ),
        "put in": lambda s: cases.update_case(
            s, boss, shop.id, "TC-2", CaseUpdate.model_validate({"revision": 1} | using)
        ),
        "create": lambda s: cases.create_case(
            s, boss, shop.id, CaseCreate.model_validate({"title": "New"} | using)
        ),
        "take out": lambda s: cases.update_case(
            s, boss, shop.id, "TC-1", CaseUpdate(revision=1, steps=[])
        ),
        "archive": lambda s: cases.archive_case(s, boss, shop.id, "TC-1"),
    }
    done = while_open(shop, works[how], lambda: edit(shop, made, steps=CHANGED))
    expected = {"put in": 2, "create": 2, "take out": 0}
    assert done["updated_cases"] == expected.get(how, 1)
    if how == "title":
        case = shop.call("sam", "GET", "/TC-1")
        assert (case["title"], case["version"]) == ("New", 3)
    check_cases(shop)


@pytest.mark.parametrize("how", ["title", "put in", "create"])
def test_a_case_waits_for_an_edit_and_never_saves_the_old_text(shop: Shop, how: str) -> None:
    boss = principal(shop, "boss")
    made = make(shop)
    shop.create(steps=[use(made)])
    shop.create()
    using: dict[str, Any] = {"steps": [step("First"), use(made)]}
    works: dict[str, Callable[[], Any]] = {
        "title": lambda: shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "title": "New"}, 409),
        "put in": lambda: shop.call("mia", "PATCH", "/TC-2", {"revision": 1} | using),
        "create": lambda: shop.create(**using),
    }
    answer = while_open(
        shop,
        lambda s: shared_steps.update_shared_step(s, boss, shop.id, made["id"], NEW_TEXT),
        works[how],
    )
    if how == "title":
        assert answer["error"]["code"] == "stale_revision"
    else:
        assert answer["steps"] == [step("First"), filled(made, CHANGED)]
    check_cases(shop)


def test_deleting_and_putting_it_in_a_case_take_turns(shop: Shop) -> None:
    boss = principal(shop, "boss")
    first, second = make(shop, "First"), make(shop, "Second")
    shop.create()
    body = {"revision": 1, "steps": [use(first)]}
    answer = while_open(
        shop,
        lambda s: shared_steps.delete_shared_step(s, boss, shop.id, first["id"]),
        lambda: shop.call("mia", "PATCH", "/TC-1", body, 404),
    )
    assert answer["error"]["message"] == "Shared step not found."
    change = CaseUpdate.model_validate({"revision": 1, "steps": [use(second)]})
    refused = while_open(
        shop,
        lambda s: cases.update_case(s, boss, shop.id, "TC-1", change),
        lambda: shared(shop, "leo", "DELETE", f"/{second['id']}", status=409),
    )
    assert "Archive it instead" in refused["error"]["message"]
    assert shop.call("sam", "GET", "/TC-1")["steps"] == [filled(second)]


def test_everyone_saves_cases_and_shared_steps_at_once(shop: Shop) -> None:
    """Real transactions side by side: no deadlock, no error and nothing lost."""
    boss = principal(shop, "boss")
    made = [make(shop, f"Shared {number}")["id"] for number in range(3)]
    count = 8
    for number in range(count):
        shop.create(key=f"AB-{number}", steps=[{"shared_step_id": made[number % 3]}])
    barrier = threading.Barrier(8)

    def text_of(which: int) -> Callable[[Session, int], object]:
        def change(session: Session, turn: int) -> object:
            now = shared_steps.get_shared_step(session, boss, shop.id, made[which])
            steps = [step(f"Text {which} {turn}"), step("End")]
            data = SharedStepUpdate.model_validate({"revision": now.revision, "steps": steps})
            return shared_steps.update_shared_step(session, boss, shop.id, made[which], data)

        return change

    def save(order: int, **extra: object) -> Callable[[Session, int], object]:
        def change(session: Session, turn: int) -> object:
            key = f"AB-{turn % count}"
            now = cases.get_case(session, boss, shop.id, key)
            ids = [made[turn % 3], made[(turn + 1) % 3]][::order]
            steps = [*({"shared_step_id": which} for which in ids), step(f"Own {turn}")]
            data = {"revision": now.revision, "steps": steps} | extra
            return cases.update_case(session, boss, shop.id, key, CaseUpdate.model_validate(data))

        return change

    def title(session: Session, turn: int) -> object:
        key = f"AB-{-turn % count}"
        now = cases.get_case(session, boss, shop.id, key)
        data = CaseUpdate(revision=now.revision, title=f"Title {turn}")
        return cases.update_case(session, boss, shop.id, key, data)

    def create(session: Session, turn: int) -> object:
        steps = [{"shared_step_id": which} for which in made[::-1]]
        data = CaseCreate.model_validate({"title": f"New {turn}", "steps": steps})
        return cases.create_case(session, boss, shop.id, data)

    def run(work: Callable[[Session, int], object]) -> int:
        """Goes on until it was in time 10 times: most of the others are quicker."""
        done = turn = 0
        barrier.wait()
        while done < 10 and turn < 1000:
            turn += 1
            try:
                with shop.world.database.transaction() as session:
                    work(session, turn)
                    done += 1
            except AppError:
                pass  # Someone else was first, and it says so.
        return done

    works = [*(text_of(which) for which in range(3)), save(1), save(-1), title, create]
    works.append(save(-1, tags=["tagged"]))
    with ThreadPoolExecutor(8) as pool:
        done = [future.result(120) for future in [pool.submit(run, work) for work in works]]
    assert done == [10] * 8
    check_cases(shop)


@pytest.mark.parametrize("path", ["/TC-1", "/TC-1/versions/1", "/../shared-steps", "steps"])
def test_a_read_fits_together_whenever_a_change_gets_in_between(shop: Shop, path: str) -> None:
    boss = principal(shop, "boss")
    number, happened = 0, True
    while happened:
        number += 1
        with shop.world.database.transaction() as session:
            session.execute(text("TRUNCATE test_cases, shared_steps CASCADE"))
        made = make(shop, "Old")
        shop.create(key="TC-1", steps=[use(made)])
        data = SharedStepUpdate.model_validate({"revision": 1, "name": "New", "steps": CHANGED[:2]})

        def change(which: int = made["id"], data: SharedStepUpdate = data) -> None:
            with shop.world.database.transaction() as session:
                shared_steps.update_shared_step(session, boss, shop.id, which, data)

        with after_statement(number, change) as was_changed:
            answer = shop.call(
                "sam", "GET", f"/../shared-steps/{made['id']}" if path == "steps" else path
            )
            happened = was_changed()
        if path == "/../shared-steps":
            answer = answer["items"][0]
            assert (answer["name"], answer["step_count"]) in (("Old", 3), ("New", 2))
        elif path == "steps":
            assert (answer["name"], len(answer["steps"])) in (("Old", 3), ("New", 2))
        elif path == "/TC-1":
            shown = answer["steps"][0]
            now = (shown["name"], len(shown["steps"]), answer["version"])
            assert now in (("Old", 3, 1), ("New", 2, 2))
        else:
            assert len(answer["steps"][0]["steps"]) == 3
    assert number > 3


LOSSES = {"removed": 404, "viewer": 403, "revoked": 401}


@pytest.mark.parametrize("what", ["create", "edit", "archive", "restore", "delete", "case"])
@pytest.mark.parametrize("how", LOSSES)
def test_nobody_changes_anything_after_losing_the_right_while_waiting(
    shop: Shop, what: str, how: str
) -> None:
    if (what, how) == ("delete", "revoked"):
        return  # Not for tokens at all.
    boss = principal(shop, "boss")
    leo = principal(shop, "leo").user.id
    made, away = make(shop), make(shop, "Away")
    shared(shop, "mia", "POST", f"/{away['id']}/archive")
    shop.create()
    token_id, raw = make_token(shop.world, shop.id, "ci", role="qa_lead", kind="ci")
    url = f"{shop.project_url}/shared-steps"
    requests: dict[str, tuple[str, str, object]] = {
        "create": ("POST", url, {"name": "New", "steps": SIGN_IN}),
        "edit": ("PATCH", f"{url}/{made['id']}", {"revision": 1, "steps": CHANGED}),
        "archive": ("POST", f"{url}/{made['id']}/archive", None),
        "restore": ("POST", f"{url}/{away['id']}/restore", None),
        "delete": ("DELETE", f"{url}/{made['id']}", None),
        # Waits for the shared step and not for the project.
        "case": ("PATCH", f"{shop.url}/TC-1", {"revision": 1, "steps": [use(made)]}),
    }
    method, path, body = requests[what]
    headers = {"Authorization": f"Bearer {raw}"} if how == "revoked" else shop.headers["leo"]
    before = len(shop.world.audit())

    def first(session: Session) -> None:
        # Changes nothing, but holds the project and the shared step.
        shared_steps.set_archived(session, boss, shop.id, made["id"], archived=False)
        if how == "removed":
            projects.remove_member(session, boss, shop.id, leo)
        elif how == "viewer":
            projects.change_member_role(session, boss, shop.id, leo, Role.VIEWER)
        else:
            projects.revoke_token(session, boss, shop.id, token_id)

    answer = while_open(
        shop, first, lambda: shop.world.client.request(method, path, json=body, headers=headers)
    )
    assert answer.status_code == LOSSES[how], answer.text
    assert len(shop.world.audit()) == before + 1  # Only that the right was taken away.


# AC13


def test_an_edit_that_reaches_500_cases_is_quick_and_takes_a_fixed_number_of_statements(
    shop: Shop, monkeypatch: pytest.MonkeyPatch
) -> None:
    with shop.world.database.transaction() as session:
        add_many_cases(session, shop.id)
    statements: list[str] = []

    def count(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement)

    # `stream` in tms/core/db.py goes past the engine.
    send = psycopg.Cursor.stream

    def count_stream(self: Any, query: str, *args: Any, **options: Any) -> Any:
        statements.append(query)
        return send(self, query, *args, **options)

    monkeypatch.setattr(psycopg.Cursor, "stream", count_stream)
    taken = []
    for size in (2, 500):
        made = make(shop, f"In {size}")
        with shop.world.database.transaction() as session:
            # As if each had been saved with the shared step in front of its own steps.
            entry = json.dumps([{"shared_step_id": made["id"], "steps": SIGN_IN}])
            session.execute(
                text(
                    "WITH using_it AS (SELECT * FROM test_cases ORDER BY id LIMIT :size),"
                    " raised AS (UPDATE test_cases c SET current_version = c.current_version + 1"
                    " FROM using_it u WHERE u.id = c.id)"
                    " INSERT INTO test_case_versions (project_id, test_case_id, version, title,"
                    " preconditions, steps_json, created_by_ref)"
                    " SELECT v.project_id, v.test_case_id, v.version + 1, v.title, '',"
                    " CAST(:entry AS jsonb) || v.steps_json, 'user:1' FROM using_it u"
                    " JOIN test_case_versions v ON v.test_case_id = u.id"
                    " AND v.version = u.current_version"
                ),
                {"size": size, "entry": entry},
            )
        event.listen(shop.world.database.engine, "before_cursor_execute", count)
        try:
            statements.clear()
            start = time.monotonic()
            done = edit(shop, made, steps=CHANGED)
            seconds = time.monotonic() - start
            taken.append(len(statements))
        finally:
            event.remove(shop.world.database.engine, "before_cursor_execute", count)
        assert (done["updated_cases"], done["case_count"]) == (size, size)
    assert taken[0] == taken[1] <= 25, taken
    assert seconds < 5
    with shop.world.database.transaction() as session:
        session.execute(text("ANALYZE test_case_versions"))
        plan = "\n".join(
            session.scalars(
                text(
                    "EXPLAIN SELECT test_case_id FROM test_case_versions WHERE project_id = :p AND"
                    " steps_json @> jsonb_build_array(jsonb_build_object('shared_step_id', 1))"
                ),
                {"p": shop.id},
            )
        )
    assert "ix_test_case_versions_steps_json" in plan


def test_an_edit_never_holds_the_steps_of_all_cases_in_memory(shop: Shop) -> None:
    """The free server has 512 MB, and the steps of all cases together can be far more."""
    boss = principal(shop, "boss")
    made, other = make(shop), make(shop, "Other", [step("Stays")])
    # Mostly signs, because the words for the search are held, up to 100,000 letters each.
    own = [step("Do ö", " ? " * 600, "") for _ in range(90)]
    count = 40
    case = shop.create(steps=[use(made), use(other), step("x"), use(made)], preconditions="Pré")
    entry = {"shared_step_id": made["id"], "steps": SIGN_IN}
    stored = [entry, {"shared_step_id": other["id"], "steps": [step("Stays")]}, *own, entry]
    with shop.world.database.transaction() as session:
        for number in range(count):
            cases.create_case(session, boss, shop.id, CaseCreate(title=f"Big {number}"))
        # Written straight into the table, because so much text is slow to send.
        session.execute(text("ALTER TABLE test_case_versions DISABLE TRIGGER USER"))
        session.execute(
            text("UPDATE test_case_versions SET steps_json = :steps WHERE title LIKE 'Big %'"),
            {"steps": json.dumps(stored, ensure_ascii=False)},
        )
        session.execute(text("ALTER TABLE test_case_versions ENABLE TRIGGER USER"))
    size = count * len(json.dumps(stored, ensure_ascii=False))

    gc.collect()
    tracemalloc.start()
    try:
        with shop.world.database.transaction() as session:
            done = shared_steps.update_shared_step(session, boss, shop.id, made["id"], NEW_TEXT)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert done.updated_cases == count + 1
    assert peak < size / 2, (peak, size)

    # The database made the steps, and only the text of this shared step is other.
    assert shop.call("sam", "GET", "/TC-1")["steps"] == [
        filled(made, CHANGED),
        *case["steps"][1:3],
        filled(made, CHANGED),
    ]
    now = {**entry, "steps": CHANGED}
    with shop.world.database.transaction() as session:
        written = session.scalars(
            text("SELECT steps_json FROM test_case_versions WHERE title LIKE 'Big %' AND version=2")
        ).all()
    assert written == [[now, *stored[1:-1], now]] * count
    check_cases(shop)


@pytest.mark.parametrize("nth", [1, 3, 5])
def test_an_error_in_the_middle_of_an_edit_undoes_it_and_frees_everything(
    shop: Shop, monkeypatch: pytest.MonkeyPatch, nth: int
) -> None:
    made = make(shop)
    # Far more than the buffers of the connection hold, so the database is still sending.
    big = [step("x" * 2000, "y" * 2000, "z" * 2000)] * 90
    for _ in range(5):
        with shop.world.database.transaction() as session:
            data = CaseCreate.model_validate({"title": "Big", "steps": [use(made), *big]})
            cases.create_case(session, principal(shop, "boss"), shop.id, data)
    before = shop.call("sam", "GET", "/TC-1")
    logged = len(shop.world.audit())
    seen = []

    def fail(*args: Any) -> dict[str, str]:
        seen.append(args)
        if len(seen) == nth:
            raise RuntimeError("Broken")
        return cases.search_columns(*args)

    errors = []
    boss = principal(shop, "boss")

    def work() -> None:
        try:
            with shop.world.database.transaction() as session:
                shared_steps.update_shared_step(session, boss, shop.id, made["id"], NEW_TEXT)
        except RuntimeError as error:
            errors.append(str(error))

    with monkeypatch.context() as patch:
        patch.setattr(shared_steps, "search_columns", fail)
        # A daemon and not a request to the app, because nothing can stop a rollback that
        # waits for its own connection, and the tests would never end.
        request = threading.Thread(target=work, daemon=True)
        request.start()
        request.join(10)
        if request.is_alive():
            with shop.world.database.transaction() as session:  # Frees its locks for other tests.
                session.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                        " WHERE datname = current_database() AND pid <> pg_backend_pid()"
                    )
                )
            pytest.fail("The rollback hangs")
    assert errors == ["Broken"]
    assert shop.call("sam", "GET", "/TC-1") == before
    assert shared(shop, "sam", path=f"/{made['id']}") == made | {"case_count": 5, "was_used": True}
    assert len(shop.world.audit()) == logged
    again = edit(shop, made, steps=CHANGED)
    assert (again["updated_cases"], again["revision"]) == (5, 2)


# The library list


def test_the_library_is_sorted_by_name_and_read_completely(shop: Shop) -> None:
    for name in ("banana", "Ábaco", "Zebra", "apple", "abaco", "100% & _more"):
        make(shop, name)
    order = ["100% & _more", "Ábaco", "abaco", "apple", "banana", "Zebra"]
    assert names(shop) == order
    seen, cursor = [], ""
    while True:
        page = shared(shop, "sam", path=f"?limit=2{cursor}")
        assert page["total"] == 6
        seen += [item["name"] for item in page["items"]]
        if not page["next_cursor"]:
            break
        cursor = f"&cursor={page['next_cursor']}"
    assert seen == order
    for q, expected in {
        "ABACO": ["Ábaco", "abaco"],
        "ábaco": ["Ábaco", "abaco"],
        "more 100": ["100% & _more"],
        "%": ["100% & _more"],
        "_": ["100% & _more"],
        "\\": [],
        " ": order,
    }.items():
        assert names(shop, f"?q={quote(q)}") == expected, q
    other = shared(shop, "sam", path="?limit=1&q=a")["next_cursor"]
    for query in (f"?cursor={other}", "?cursor=x", "?limit=0", "?limit=101", "?q=%00", "?x=1"):
        assert shared(shop, "sam", path=query, status=422)["error"]["code"] == "validation_error"


# AC14


@pytest.mark.parametrize("name", ["sam", "mia", "leo", "boss"])
def test_what_each_role_can_do(shop: Shop, name: str) -> None:
    made = make(shop)
    path = f"/{made['id']}"
    before = len(shop.world.audit())
    for read in ("", path, f"{path}/cases"):
        shared(shop, name, path=read)
    writes = name != "sam"
    calls: list[tuple[str, str, object, int, bool]] = [
        ("POST", "", {"name": "New", "steps": SIGN_IN}, 201, writes),
        ("PATCH", path, {"revision": 1, "name": "Other"}, 200, writes),
        ("POST", f"{path}/archive", None, 200, writes),
        ("POST", f"{path}/restore", None, 200, writes),
        ("DELETE", path, None, 204, name in ("leo", "boss")),
    ]
    for method, where, body, status, allowed in calls:
        if allowed:
            shared(shop, name, method, where, body, status)
        else:
            error = shared(shop, name, method, where, body, 403)["error"]
            assert error["code"] == "forbidden"
    assert len(shop.world.audit()) - before == sum(allowed for *_, allowed in calls)


def test_an_edit_is_logged_for_the_shared_step_and_for_each_case(shop: Shop) -> None:
    made = make(shop)
    for _ in range(2):
        shop.create(steps=[use(made)])
    edit(shop, made, steps=CHANGED)
    rows = shop.world.audit()[-3:]
    mia = principal(shop, "mia").actor_ref
    assert {(row.actor_ref, row.project_id) for row in rows} == {(mia, shop.id)}
    assert {(row.action, row.entity_type) for row in rows} == {
        ("test_case.update", "test_case"),
        ("shared_step.update", "shared_step"),
    }
    by_key = {row.changes_json.get("key"): row.changes_json for row in rows}
    assert by_key["TC-2"] == {
        "key": "TC-2",
        "version": {"from": 1, "to": 2},
        "content": ["steps"],
        "shared_step": {"id": made["id"], "name": "Sign in"},
    }
    assert by_key[None] == {"name": "Sign in", "content": ["steps"], "updated_cases": 2}


@pytest.mark.parametrize("which", ["record", "record_many"])
def test_an_edit_that_cannot_be_logged_is_not_made(
    shop: Shop, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    made = make(shop)
    case = shop.create(steps=[use(made)])

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("The log is full")

    with monkeypatch.context() as patch:
        patch.setattr(audit, which, fail)
        edit(shop, made, 500, steps=CHANGED)
    assert shop.call("sam", "GET", "/TC-1") == case
    assert shared(shop, "sam", path=f"/{made['id']}")["steps"] == SIGN_IN


# The migration


def test_going_back_to_s03_keeps_the_text_as_ordinary_steps() -> None:
    url = database_url("_migrations")
    create_database(url, replace=True)
    config = alembic_config(url)
    command.upgrade(config, "s03")
    engine = create_engine(url)
    plain = [step("One"), step("Two")]
    versions = {
        1: plain,
        2: [
            plain[0],
            {"shared_step_id": 1, "steps": SIGN_IN},
            {"shared_step_id": 2, "steps": plain},
        ],
        3: [],
    }
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO projects (name, slug) VALUES ('P', 'p')"))
        connection.execute(
            text(
                "INSERT INTO test_cases (project_id, key_code, title, priority, kind, status,"
                " is_archived, current_version, revision, created_by_ref, updated_by_ref,"
                " search_title, search_body) VALUES (1, 'TC-1', 'Pay', 'low', 'manual', 'draft',"
                " false, 3, 3, 'user:1', 'user:1', '', '')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO test_case_versions (project_id, test_case_id, version, title,"
                " preconditions, steps_json, created_by_ref)"
                " VALUES (1, 1, :version, 'Pay', '', CAST(:steps AS jsonb), 'user:1')"
            ),
            [{"version": number, "steps": json.dumps(steps)} for number, steps in versions.items()],
        )
    read = text("SELECT steps_json FROM test_case_versions ORDER BY version")
    command.upgrade(config, "s04")
    with engine.connect() as connection:
        assert list(connection.scalars(read)) == list(versions.values())
    command.downgrade(config, "s03")
    with engine.connect() as connection:
        assert list(connection.scalars(read)) == [plain, [plain[0], *SIGN_IN, *plain], []]
        with pytest.raises(Exception, match="never changes"):
            connection.execute(text("UPDATE test_case_versions SET title = 'x'"))
    command.upgrade(config, "s04")
    engine.dispose()
