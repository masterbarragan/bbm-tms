"""Slice S02: test cases and versions, through the API."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from tests.conftest import World, after_statement
from tests.test_mcp import make_token
from tms.access import Role, UserPrincipal
from tms.core.errors import AppError, Conflict, NotFound, StaleRevision
from tms.features.accounts.models import User
from tms.features.cases import service
from tms.features.cases.schemas import CaseCreate, CaseUpdate

STEPS = [
    {"action": "Open the cart", "data": "", "expected": "The total is shown"},
    {"action": "Choose the saved card", "data": "Visa 4242", "expected": ""},
    {"action": "Confirm", "data": "", "expected": "Line one\nLine two"},
]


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
        self.url = f"/api/v1/projects/{self.id}/test-cases"
        self.headers = {name: world.login(name) for name in ("boss", "leo", "mia", "sam")}

    def call(
        self, name: str, method: str, path: str = "", body: object = None, status: int = 200
    ) -> Any:
        response = self.world.client.request(
            method, self.url + path, json=body, headers=self.headers[name]
        )
        assert response.status_code == status, response.text
        return response.json() if response.content else None

    def create(self, name: str = "mia", **fields: object) -> Any:
        return self.call(name, "POST", body={"title": "Pay"} | fields, status=201)

    def error(self, name: str, method: str, path: str, body: object, status: int) -> Any:
        return self.call(name, method, path, body, status)["error"]

    def actions(self) -> list[str]:
        return [row.action.removeprefix("test_case.") for row in self.world.audit()]


@pytest.fixture
def shop(world: World) -> Shop:
    return Shop(world)


def test_a_new_case_gets_the_next_key_and_keeps_its_steps_in_order(shop: Shop) -> None:
    case = shop.create(title="  Pay with a saved card ", steps=STEPS, preconditions="One card.")
    assert case | {"created_at": "", "updated_at": ""} == {
        "key": "TC-1",
        "title": "Pay with a saved card",
        "preconditions": "One card.",
        "steps": STEPS,
        "priority": "medium",
        "kind": "manual",
        "status": "draft",
        "is_archived": False,
        "version": 1,
        "revision": 1,
        "created_by": "Mia",
        "created_at": "",
        "updated_by": "Mia",
        "updated_at": "",
    }
    assert shop.create()["key"] == "TC-2"
    assert shop.call("sam", "GET", "/tc-1") == case


def test_an_own_key_is_unique_in_its_project_only(shop: Shop) -> None:
    assert shop.create(key=" shop-101 ")["key"] == "SHOP-101"
    error = shop.error("mia", "POST", "", {"title": "Pay", "key": "Shop-101"}, 409)
    assert error["code"] == "conflict"
    assert error["details"] == [{"field": "key", "message": error["message"]}]
    assert "SHOP-101" in error["message"]
    other = shop.world.project("mobile-app", mia=Role.QA_LEAD)
    same = shop.world.client.post(
        f"/api/v1/projects/{other}/test-cases",
        json={"title": "Pay", "key": "SHOP-101"},
        headers=shop.headers["mia"],
    )
    assert same.status_code == 201
    assert shop.actions() == ["create", "create"]


def test_automatic_numbers_skip_keys_that_are_or_were_in_use(shop: Shop) -> None:
    for key in ("TC-1", "TC-2", "TC-4"):
        shop.create(key=key)
    assert shop.create()["key"] == "TC-3"
    assert shop.create()["key"] == "TC-5"
    # Deleted: the newest automatic key, and a typed one that is still ahead.
    shop.create(key="TC-7")
    for key in ("TC-5", "TC-7"):
        shop.call("leo", "DELETE", f"/{key}", status=204)
    assert [shop.create()["key"] for _ in range(2)] == ["TC-6", "TC-8"]
    # A number far away does not move the counter there.
    shop.create(key="TC-" + "9" * 40)
    shop.call("leo", "DELETE", "/TC-" + "9" * 40, status=204)
    assert shop.create()["key"] == "TC-9"


def test_automatic_numbers_get_past_a_long_row_of_used_keys(shop: Shop) -> None:
    fill(shop, 250)
    assert shop.create()["key"] == "TC-251"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"title": "   "}, "title"),
        ({"title": "x" * 201}, "title"),
        ({}, "title"),
        ({"title": "a\x00b"}, "title"),
        ({"title": "Pay", "preconditions": "x" * 5001}, "preconditions"),
        ({"title": "Pay", "steps": [STEPS[0], STEPS[1], {"action": " "}]}, "steps.2.action"),
        ({"title": "Pay", "steps": [{"action": "x" * 2001}]}, "steps.0.action"),
        ({"title": "Pay", "steps": [{"action": "Go", "data": "x" * 2001}]}, "steps.0.data"),
        ({"title": "Pay", "steps": [{"action": "Go", "expected": "\x00"}]}, "steps.0.expected"),
        ({"title": "Pay", "steps": [{"action": "Go", "expect": "x"}]}, "steps.0.expect"),
        ({"title": "Pay", "steps": [STEPS[0]] * 101}, "steps"),
        ({"title": "Pay", "priority": "urgent"}, "priority"),
        ({"title": "Pay", "kind": "robot"}, "kind"),
        ({"title": "Pay", "status": "done"}, "status"),
        *(
            ({"title": "Pay", "key": key}, "key")
            for key in ("TC1", "1-TC", "TC-", "TC-A", "T_C-1", "TC 1-1", "É-1", "", "T-" + "1" * 49)
        ),
    ],
)
def test_a_field_that_breaks_its_rules_is_named(
    shop: Shop, body: dict[str, object], field: str
) -> None:
    error = shop.error("mia", "POST", "", body, 422)
    assert error["code"] == "validation_error"
    assert [detail["field"] for detail in error["details"]] == [field]
    assert shop.world.audit() == []


def test_the_largest_values_and_a_full_list_of_steps_are_kept(shop: Shop) -> None:
    steps = [{"action": f"Step {number}", "data": "", "expected": ""} for number in range(100)]
    case = shop.create(title="x" * 200, preconditions="y" * 5000, steps=steps, key="T-" + "1" * 48)
    assert case["steps"] == steps
    assert (len(case["title"]), len(case["preconditions"]), len(case["key"])) == (200, 5000, 50)


@pytest.mark.parametrize("path", ["?limit=0", "?limit=101", "?cursor=abc"])
def test_list_settings_are_checked(shop: Shop, path: str) -> None:
    assert shop.error("sam", "GET", path, None, 422)["code"] == "validation_error"


@pytest.mark.parametrize(
    "change",
    [{"title": "Pay by card"}, {"preconditions": "Signed in."}, {"steps": STEPS[::-1]}],
)
def test_changed_content_makes_a_version_and_the_old_one_stays(
    shop: Shop, change: dict[str, object]
) -> None:
    shop.create(steps=STEPS)
    before = shop.call("sam", "GET", "/TC-1/versions/1")
    case = shop.call("leo", "PATCH", "/TC-1", {"revision": 1} | change)
    assert (case["version"], case["revision"], case["updated_by"]) == (2, 2, "Leo")
    assert change.items() <= case.items()
    assert shop.call("sam", "GET", "/TC-1/versions/1") == before
    assert before | {"created_at": ""} == {
        "version": 1,
        "title": "Pay",
        "preconditions": "",
        "steps": STEPS,
        "created_by": "Mia",
        "created_at": "",
    }
    now = shop.call("sam", "GET", "/TC-1/versions/2")
    assert change.items() <= now.items()
    history = shop.call("sam", "GET", "/TC-1/versions")
    assert [(row["version"], row["created_by"]) for row in history] == [(2, "Leo"), (1, "Mia")]
    assert history[0]["title"] == case["title"]


def test_the_database_refuses_to_change_a_stored_version(shop: Shop) -> None:
    shop.create()
    with (
        pytest.raises(DBAPIError, match="never changes"),
        shop.world.database.transaction() as session,
    ):
        session.execute(text("UPDATE test_case_versions SET title = 'Other'"))
    assert shop.call("sam", "GET", "/TC-1/versions/1")["title"] == "Pay"


def test_a_version_cannot_belong_to_another_project(shop: Shop) -> None:
    shop.create()
    other = shop.world.project("other", mia=Role.ADMIN)
    with (
        pytest.raises(DBAPIError, match="fk_test_case_versions"),
        shop.world.database.transaction() as session,
    ):
        session.execute(
            text(
                "INSERT INTO test_case_versions (project_id, test_case_id, version, title,"
                " preconditions, steps_json, created_by_ref)"
                " SELECT :other, id, 2, 'x', '', '[]', 'user:1' FROM test_cases"
            ),
            {"other": other},
        )


def test_details_change_without_a_new_version(shop: Shop) -> None:
    shop.create()
    change = {"priority": "critical", "kind": "automated", "status": "active"}
    case = shop.call("mia", "PATCH", "/TC-1", {"revision": 1} | change)
    assert (case["version"], case["revision"]) == (1, 2)
    assert change.items() <= case.items()
    assert len(shop.call("mia", "GET", "/TC-1/versions")) == 1


def test_saving_without_a_change_writes_nothing(shop: Shop) -> None:
    created = shop.create(title="Pay", preconditions="One\ntwo", steps=[*STEPS, {"action": "Go"}])
    fields = ("title", "preconditions", "steps", "priority", "kind", "status")
    same = {name: created[name] for name in fields}
    windows = same | {"title": " Pay ", "preconditions": "One\r\ntwo"}
    for body in ({}, same, windows):
        assert shop.call("leo", "PATCH", "/TC-1", {"revision": 1} | body) == created
    assert shop.actions() == ["create"]


@pytest.mark.parametrize("body", [{"title": "x"}, {"revision": 1, "title": None}])
def test_an_update_needs_a_revision_and_real_values(shop: Shop, body: dict[str, object]) -> None:
    shop.create()
    assert shop.error("mia", "PATCH", "/TC-1", body, 422)["code"] == "validation_error"


def test_a_key_cannot_be_changed(shop: Shop) -> None:
    shop.create()
    error = shop.error("mia", "PATCH", "/TC-1", {"revision": 1, "key": "TC-9"}, 422)
    assert error["details"][0]["field"] == "key"


@pytest.mark.parametrize("change", [{"title": "Leo was here"}, {"priority": "low"}])
def test_an_old_revision_overwrites_nothing(shop: Shop, change: dict[str, object]) -> None:
    shop.create()
    leos = shop.call("leo", "PATCH", "/TC-1", {"revision": 1} | change)
    mine = {"title": "Mia was here", "priority": "high"}
    error = shop.error("mia", "PATCH", "/TC-1", {"revision": 1} | mine, 409)
    assert error["code"] == "stale_revision"
    assert error["message"].startswith("Leo changed this test case")
    assert shop.call("mia", "GET", "/TC-1") == leos
    # Hers on top: both stay in the history.
    top = shop.call("mia", "PATCH", "/TC-1", {"revision": leos["revision"]} | mine)
    assert top["title"] == "Mia was here"
    titles = [row["title"] for row in shop.call("mia", "GET", "/TC-1/versions")]
    assert titles[:2] == ["Mia was here", leos["title"]]
    assert shop.actions() == ["create", "update", "update"]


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


Change = Callable[[Session, UserPrincipal, int], object]


def _update(session: Session, who: UserPrincipal, project: int) -> object:
    data = CaseUpdate.model_validate({"revision": 1, "title": who.user.name, "steps": STEPS})
    return service.update_case(session, who, project, "TC-1", data)


def _prioritise(session: Session, who: UserPrincipal, project: int) -> object:
    data = CaseUpdate(revision=1, priority="high")
    return service.update_case(session, who, project, "TC-1", data)


def _delete(session: Session, who: UserPrincipal, project: int) -> object:
    service.delete_case(session, who, project, "TC-1")
    return None


def _archive(session: Session, who: UserPrincipal, project: int) -> object:
    return service.archive_case(session, who, project, "TC-1")


def _restore(session: Session, who: UserPrincipal, project: int) -> object:
    return service.restore_case(session, who, project, "TC-1")


def _create_again(session: Session, who: UserPrincipal, project: int) -> object:
    return service.create_case(session, who, project, CaseCreate(title="Again", key="TC-1"))


def at_the_same_moment(shop: Shop, first: Change, second: Change) -> AppError | None:
    """Two real transactions: Boss starts `second` before Leo has committed `first`.

    Returns what `second` was refused with.
    """
    database = shop.world.database
    with database.transaction() as session:
        people = {user.name: UserPrincipal(user) for user in session.query(User)}

    def run_second() -> AppError | None:
        try:
            with database.transaction() as session:
                second(session, people["Boss"], shop.id)
        except AppError as exc:
            return exc
        return None

    with ThreadPoolExecutor(1) as pool:
        with database.transaction() as session:
            first(session, people["Leo"], shop.id)
            waiting = pool.submit(run_second)
            wait_until_blocked(shop)
        return waiting.result(timeout=10)


@pytest.mark.parametrize(
    ("first", "second", "refusal"),
    [
        (_update, _update, StaleRevision),
        (_update, _delete, Conflict),
        (_archive, _update, Conflict),
        (_delete, _update, NotFound),
        (_delete, _archive, NotFound),
    ],
)
def test_the_second_of_two_changes_sees_the_first_and_is_refused(
    shop: Shop, first: Change, second: Change, refusal: type[AppError]
) -> None:
    shop.create()
    assert type(at_the_same_moment(shop, first, second)) is refusal
    assert shop.actions() == ["create", first.__name__.removeprefix("_")]
    if first is _update:
        case = shop.call("mia", "GET", "/TC-1")
        assert (case["title"], case["version"], case["revision"]) == ("Leo", 2, 2)


def test_archiving_during_an_update_keeps_both(shop: Shop) -> None:
    shop.create()
    assert at_the_same_moment(shop, _update, _archive) is None
    case = shop.call("mia", "GET", "/TC-1")
    assert (case["title"], case["is_archived"]) == ("Leo", True)
    # Two changes, so two steps. Counting from the old revision would lose one.
    assert (case["version"], case["revision"]) == (2, 3)


@pytest.mark.parametrize("change", [_archive, _restore])
def test_the_same_move_twice_at_once_counts_once(shop: Shop, change: Change) -> None:
    shop.create()
    if change is _restore:
        shop.call("mia", "POST", "/TC-1/archive")
    before = len(shop.actions())
    assert at_the_same_moment(shop, change, change) is None
    assert len(shop.actions()) == before + 1
    assert shop.call("mia", "GET", "/TC-1")["updated_by"] == "Leo"


def test_a_deleted_key_remembers_a_change_made_at_the_last_moment(shop: Shop) -> None:
    shop.create()
    assert at_the_same_moment(shop, _prioritise, _delete) is None
    assert shop.create(key="TC-1")["revision"] == 3


def test_a_case_created_again_during_the_delete_starts_after_it(shop: Shop) -> None:
    shop.create()
    assert at_the_same_moment(shop, _delete, _create_again) is None
    assert shop.call("mia", "GET", "/TC-1")["revision"] == 2


def test_text_for_a_deleted_case_never_lands_on_a_new_one_with_its_key(shop: Shop) -> None:
    shop.create(key="AB-1", title="Old")
    shop.call("mia", "PATCH", "/AB-1", {"revision": 1, "priority": "low"})
    for round_number in range(2):
        shop.call("leo", "DELETE", "/AB-1", status=204)
        case = shop.create("leo", key="AB-1", title="New")
        assert (case["version"], case["revision"]) == (1, 3 + round_number)
        for revision in range(1, case["revision"]):
            body = {"revision": revision, "title": "Old text"}
            error = shop.error("mia", "PATCH", "/AB-1", body, 409)
            assert error["code"] == "stale_revision"
        assert shop.call("mia", "GET", "/AB-1") == case
    # Another project knows nothing of it.
    other = shop.world.project("mobile-app", mia=Role.QA_LEAD)
    made = shop.world.client.post(
        f"/api/v1/projects/{other}/test-cases",
        json={"title": "Pay", "key": "AB-1"},
        headers=shop.headers["mia"],
    )
    assert made.json()["revision"] == 1


def test_creating_and_numbering_never_read_the_audit_log(shop: Shop) -> None:
    shop.create()
    shop.call("leo", "DELETE", "/TC-1", status=204)
    statements: list[str] = []

    def note(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(shop.world.database.engine, "before_cursor_execute", note)
    try:
        assert shop.create()["key"] == "TC-2"
    finally:
        event.remove(shop.world.database.engine, "before_cursor_execute", note)
    about_audit = [statement for statement in statements if "audit_logs" in statement]
    assert [statement.split()[0] for statement in about_audit] == ["INSERT"]


def change_now(shop: Shop, change: Change) -> Callable[[], None]:
    """Saves `change` at once. It fails if a reader makes it wait."""
    with shop.world.database.transaction() as session:
        boss = UserPrincipal(session.query(User).filter_by(name="Boss").one())

    def run() -> None:
        with shop.world.database.transaction() as session:
            session.execute(text("SET LOCAL lock_timeout = '2s'"))
            change(session, boss, shop.id)

    return run


@pytest.mark.parametrize("change", [_update, _delete, _archive])
@pytest.mark.parametrize("path", ["/TC-1", "/TC-1/versions", "/TC-1/versions/1", ""])
def test_a_read_fits_together_whenever_a_change_gets_in_between(
    shop: Shop, path: str, change: Change
) -> None:
    number, happened = 0, True
    while happened:
        number += 1
        with shop.world.database.transaction() as session:
            session.execute(text("TRUNCATE test_case_versions, test_cases, deleted_test_case_keys"))
            session.execute(text("UPDATE projects SET last_case_number = 0"))
        shop.create()
        with after_statement(number, change_now(shop, change)) as was_changed:
            response = shop.world.client.get(shop.url + path, headers=shop.headers["sam"])
            happened = was_changed()
        answer = response.json()
        if response.status_code == 404:
            assert change is _delete
            assert answer["error"]["message"] == "Test case not found."
            continue
        assert response.status_code == 200, f"after statement {number}: {response.text}"
        if path == "":
            assert answer["total"] == len(answer["items"])
        elif path == "/TC-1/versions":
            assert [item["version"] for item in answer] in ([1], [2, 1])
        elif path == "/TC-1":
            # The title is stored with the case, the steps with the version.
            now = [answer[name] for name in ("title", "steps", "version", "revision")]
            after = ["Pay", [], 1, 2] if change is _archive else ["Boss", STEPS, 2, 2]
            assert now in (["Pay", [], 1, 1], after)
        else:
            assert (answer["version"], answer["title"]) == (1, "Pay")
    assert number > 3  # Signing in, the project and the case are read at least.


@pytest.mark.parametrize("change", [_update, _delete])
def test_reads_do_not_wait_for_a_change_that_is_not_saved_yet(shop: Shop, change: Change) -> None:
    case = shop.create()
    with shop.world.database.transaction() as session:
        boss = UserPrincipal(session.query(User).filter_by(name="Boss").one())
    with ThreadPoolExecutor(1) as pool, shop.world.database.transaction() as session:
        change(session, boss, shop.id)
        for path in ("/TC-1", "/TC-1/versions", "/TC-1/versions/1", ""):
            answer = pool.submit(shop.call, "sam", "GET", path).result(timeout=5)
            if path == "/TC-1":
                assert answer == case


def test_a_page_past_the_last_case_still_has_the_total(shop: Shop) -> None:
    shop.create()
    assert shop.call("sam", "GET", "?cursor=1") == {"items": [], "total": 1, "next_cursor": None}


def test_new_cases_at_the_same_moment_get_different_keys(shop: Shop) -> None:
    with ThreadPoolExecutor(5) as pool:
        made = [pool.submit(shop.create) for _ in range(10)]
    assert sorted(int(m.result()["key"][3:]) for m in made) == list(range(1, 11))


def keys(shop: Shop, path: str = "") -> list[str]:
    return [case["key"] for case in shop.call("sam", "GET", path)["items"]]


def test_archiving_hides_a_case_and_restoring_brings_it_back(shop: Shop) -> None:
    first, _ = shop.create(steps=STEPS), shop.create()
    for _ in range(2):  # Repeating it changes nothing.
        archived = shop.call("mia", "POST", "/TC-1/archive")
        assert (archived["is_archived"], archived["version"], archived["revision"]) == (True, 1, 2)
    assert (keys(shop), keys(shop, "?archived=true")) == (["TC-2"], ["TC-1"])
    assert len(shop.call("sam", "GET", "/TC-1/versions")) == 1
    error = shop.error("mia", "PATCH", "/TC-1", {"revision": 2, "title": "New"}, 409)
    assert (error["code"], "Restore it" in error["message"]) == ("conflict", True)
    assert shop.error("mia", "POST", "", {"title": "x", "key": "TC-1"}, 409)["code"] == "conflict"
    for _ in range(2):
        restored = shop.call("mia", "POST", "/TC-1/restore")
    moved = ("revision", "updated_at")
    assert {k: v for k, v in restored.items() if k not in moved} == {
        k: v for k, v in first.items() if k not in moved
    }
    assert (keys(shop), keys(shop, "?archived=true")) == (["TC-2", "TC-1"], [])
    assert shop.actions() == ["create", "create", "archive", "restore"]


def test_only_a_case_without_history_can_be_deleted(shop: Shop) -> None:
    shop.create()
    shop.create()
    shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "priority": "high"})
    shop.call("mia", "PATCH", "/TC-2", {"revision": 1, "title": "Better"})
    shop.call("leo", "DELETE", "/tc-1", status=204)
    assert shop.error("leo", "DELETE", "/TC-1", None, 404)["message"] == "Test case not found."
    error = shop.error("leo", "DELETE", "/TC-2", None, 409)
    assert "Archive it instead" in error["message"]
    assert keys(shop) == ["TC-2"]
    assert shop.create()["key"] == "TC-3"


@pytest.mark.parametrize("name", ["sam", "mia", "leo", "boss"])
def test_what_each_role_can_do(shop: Shop, name: str) -> None:
    shop.create()
    shop.create()
    before = len(shop.world.audit())
    for path in ("", "/TC-1", "/TC-1/versions", "/TC-1/versions/1"):
        shop.call(name, "GET", path)
    writes = name != "sam"
    calls: list[tuple[str, str, object, int, bool]] = [
        ("POST", "", {"title": "New"}, 201, writes),
        ("PATCH", "/TC-1", {"revision": 1, "title": "New"}, 200, writes),
        ("POST", "/TC-1/archive", None, 200, writes),
        ("POST", "/TC-1/restore", None, 200, writes),
        ("DELETE", "/TC-2", None, 204, name in ("leo", "boss")),
    ]
    for method, path, body, status, allowed in calls:
        if allowed:
            shop.call(name, method, path, body, status)
        else:
            assert shop.error(name, method, path, body, 403)["code"] == "forbidden"
    assert len(shop.world.audit()) - before == sum(allowed for *_, allowed in calls)


@pytest.mark.parametrize("role", ["viewer", "qa_engineer", "qa_lead"])
def test_no_token_can_delete(shop: Shop, role: str) -> None:
    shop.create()
    _, token = make_token(shop.world, shop.id, "ci", "ci", role)
    shop.headers["token"] = {"Authorization": f"Bearer {token}"}
    assert shop.error("token", "DELETE", "/TC-1", None, 403)["code"] == "forbidden"
    if role == "viewer":
        shop.error("token", "POST", "", {"title": "New"}, 403)
    else:
        assert shop.create("token")["created_by"] == "ci (CI pipeline)"
    assert "TC-1" in keys(shop)


def test_outsiders_and_other_projects_see_nothing(shop: Shop) -> None:
    shop.create(key="SHOP-1")
    other = shop.world.project("other", eve=Role.ADMIN)
    eve = shop.world.login("eve")
    calls: list[tuple[str, str, object]] = [
        ("GET", "", None),
        ("POST", "", {"title": "New"}),
        ("GET", "/SHOP-1", None),
        ("PATCH", "/SHOP-1", {"revision": 1, "title": "New"}),
        ("POST", "/SHOP-1/archive", None),
        ("POST", "/SHOP-1/restore", None),
        ("DELETE", "/SHOP-1", None),
        ("GET", "/SHOP-1/versions", None),
        ("GET", "/SHOP-1/versions/1", None),
    ]
    for method, path, body in calls:
        outside = shop.world.client.request(method, shop.url + path, json=body, headers=eve)
        assert outside.status_code == 404, (method, path)
        assert outside.json()["error"]["message"] == "Project not found."
        if path:
            url = f"/api/v1/projects/{other}/test-cases{path}"
            own = shop.world.client.request(method, url, json=body, headers=eve)
            assert own.status_code == 404, (method, path)
            assert own.json()["error"]["message"] == "Test case not found."
    listed = shop.world.client.get(f"/api/v1/projects/{other}/test-cases", headers=eve).json()
    assert listed == {"items": [], "total": 0, "next_cursor": None}
    assert shop.actions() == ["create"]
    assert shop.error("sam", "GET", "/SHOP-1/versions/2", None, 404)["code"] == "not_found"


def test_each_change_is_audited_once(shop: Shop) -> None:
    shop.create(steps=STEPS)
    shop.create()
    shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "title": "New", "priority": "low"})
    shop.call("mia", "POST", "/TC-1/archive")
    shop.call("leo", "POST", "/TC-1/restore")
    shop.call("leo", "DELETE", "/TC-2", status=204)
    rows = shop.world.audit()
    ids = {name: f"user:{number}" for number, name in enumerate(("boss", "leo", "mia"), 1)}
    assert [(row.action, row.actor_ref, row.changes_json["key"]) for row in rows] == [
        ("test_case.create", ids["mia"], "TC-1"),
        ("test_case.create", ids["mia"], "TC-2"),
        ("test_case.update", ids["mia"], "TC-1"),
        ("test_case.archive", ids["mia"], "TC-1"),
        ("test_case.restore", ids["leo"], "TC-1"),
        ("test_case.delete", ids["leo"], "TC-2"),
    ]
    assert {(row.project_id, row.entity_type) for row in rows} == {(shop.id, "test_case")}
    assert rows[2].changes_json == {
        "key": "TC-1",
        "title": {"from": "Pay", "to": "New"},
        "priority": {"from": "medium", "to": "low"},
        "version": {"from": 1, "to": 2},
        "content": ["title"],
    }


def test_no_change_survives_without_its_audit_row(
    shop: Shop, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = shop.create()
    shop.create()
    archived = shop.call("mia", "POST", "/TC-2/archive")

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("audit failed")

    with monkeypatch.context() as patch:
        patch.setattr("tms.core.audit.record", fail)
        shop.call("mia", "POST", "", {"title": "New"}, 500)
        shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "title": "New"}, 500)
        shop.call("mia", "POST", "/TC-1/archive", None, 500)
        shop.call("mia", "POST", "/TC-2/restore", None, 500)
        shop.call("leo", "DELETE", "/TC-1", None, 500)
    assert keys(shop) == ["TC-1"]
    assert shop.call("sam", "GET", "/TC-2") == archived
    with shop.world.database.transaction() as session:
        assert session.scalar(text("SELECT count(*) FROM deleted_test_case_keys")) == 0
    assert shop.call("sam", "GET", "/TC-1") == before


def fill(shop: Shop, count: int) -> None:
    """Many cases at once. TC-1 is the oldest."""
    with shop.world.database.transaction() as session:
        session.execute(
            text(
                "WITH made AS (INSERT INTO test_cases (project_id, key_code, title, priority,"
                " kind, status, is_archived, current_version, revision, created_by_ref,"
                " updated_by_ref) SELECT :project, 'TC-' || n, 'Case ' || n, 'low', 'manual',"
                " 'draft', false, 1, 1, 'user:' || (1 + n % 4), 'agent:a' || n"
                " FROM generate_series(1, :count) n ORDER BY n RETURNING project_id, id, title)"
                " INSERT INTO test_case_versions (project_id, test_case_id, version, title,"
                " preconditions, steps_json, created_by_ref)"
                " SELECT project_id, id, 1, title, '', '[]', 'user:1' FROM made"
            ),
            {"project": shop.id, "count": count},
        )


def test_a_long_list_is_read_completely_while_it_changes(shop: Shop) -> None:
    fill(shop, 2000)
    page = shop.call("sam", "GET", "")
    assert (len(page["items"]), page["total"]) == (50, 2000)
    assert "steps" not in page["items"][0]
    seen = [case["key"] for case in page["items"]]
    shop.create(title="Newer than all")
    shop.call("mia", "POST", f"/{seen[-1]}/archive")
    while page["next_cursor"]:
        page = shop.call("sam", "GET", f"?cursor={page['next_cursor']}")
        seen += [case["key"] for case in page["items"]]
    assert seen == [f"TC-{number}" for number in range(2000, 0, -1)]


def test_the_list_takes_the_same_number_of_queries_at_any_length(shop: Shop) -> None:
    statements: list[str] = []

    def count(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement)

    def queries(path: str) -> int:
        statements.clear()
        shop.call("sam", "GET", path)
        return len(statements)

    fill(shop, 3)
    event.listen(shop.world.database.engine, "before_cursor_execute", count)
    try:
        few = queries("?limit=1")
        assert queries("?limit=3") == few
        with shop.world.database.transaction() as session:
            session.execute(text("TRUNCATE test_cases CASCADE"))
        fill(shop, 300)
        assert queries("?limit=100") == few <= 6
    finally:
        event.remove(shop.world.database.engine, "before_cursor_execute", count)
