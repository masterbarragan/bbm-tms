"""Slice S05: approving test cases and asking for changes."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from tests.conftest import Shop, after_statement, alembic_config, database_url
from tests.many_cases import add_many_cases
from tests.test_mcp import make_token
from tests.test_shared_steps import edit, make, principal, step, use, while_open
from tms.access import Principal, Role
from tms.core.db import create_database
from tms.core.errors import AppError
from tms.features.cases import service as cases
from tms.features.cases.schemas import CaseUpdate
from tms.features.projects import service as projects
from tms.features.reviews import service as reviews
from tms.features.reviews.schemas import ReviewCreate, ReviewSubmit
from tms.features.shared_steps import service as shared_steps
from tms.features.shared_steps.schemas import SharedStepUpdate


def submit(
    shop: Shop, version: int = 1, status: int = 200, who: str = "mia", **body: object
) -> Any:
    return shop.call(who, "POST", "/TC-1/submit-review", {"version": version, **body}, status)


def review(
    shop: Shop, decision: str, version: int = 1, status: int = 201, who: str = "leo", **body: object
) -> Any:
    if decision != "approve":
        body = {"comment": "Say more"} | body
    elif "case_created_at" not in body:
        body["case_created_at"] = shop.call("boss", "GET", "/TC-1")["created_at"]
    body |= {"version": version, "decision": decision}
    return shop.call(who, "POST", "/TC-1/reviews", body, status)


def state(shop: Shop, key: str = "TC-1") -> Any:
    return shop.call("sam", "GET", f"/{key}")["review"]


def history(shop: Shop) -> list[tuple[str, int, str]]:
    rows = shop.call("sam", "GET", "/TC-1/reviews")
    return [(row["action"], row["version"], row["created_by"]) for row in rows]


def queue(shop: Shop, query: str = "") -> Any:
    return shop.call("sam", "GET", f"/../reviews/queue{query}")


def waiting(shop: Shop) -> list[tuple[str, int]]:
    return [(item["key"], item["version"]) for item in queue(shop)["items"]]


def change(shop: Shop, **fields: object) -> Any:
    revision = shop.call("mia", "GET", "/TC-1")["revision"]
    return shop.call("mia", "PATCH", "/TC-1", {"revision": revision} | fields)


def approval(session: Session, who: Principal, project_id: int, key: str) -> ReviewCreate:
    """Approves the version that is there now."""
    now = cases.get_case(session, who, project_id, key)
    return ReviewCreate(version=now.version, decision="approve", case_created_at=now.created_at)


def approve_it(session: Session, who: Principal, project_id: int, key: str) -> object:
    data = approval(session, who, project_id, key)
    return reviews.add_review(session, who, project_id, key, data)


def approved_case(shop: Shop, **fields: Any) -> None:
    shop.create(**fields)
    submit(shop)
    review(shop, "approve")


# AC1


def test_a_submitted_case_waits_in_the_queue_with_name_and_time(shop: Shop) -> None:
    shop.create()
    change(shop, title="Pay by card")
    case = submit(shop, version=2, comment="New payment flow")
    assert case["review"]["status"] == "pending"
    assert case["review"]["submitted_by"] == "Mia"
    assert case == shop.call("sam", "GET", "/TC-1")
    [item] = queue(shop)["items"]
    assert item == {
        "key": "TC-1",
        "title": "Pay by card",
        "priority": "medium",
        "version": 2,
        "approved_version": None,
        "submitted_by": "Mia",
        "submitted_at": case["review"]["submitted_at"],
    }
    assert item["submitted_at"] is not None
    [row] = shop.call("sam", "GET", "/TC-1/reviews")
    assert (row["action"], row["comment"], row["created_by"]) == (
        "submitted",
        "New payment flow",
        "Mia",
    )


def test_a_repeated_submission_is_refused(shop: Shop) -> None:
    shop.create()
    submit(shop)
    assert submit(shop, status=409)["error"]["code"] == "conflict"
    assert history(shop) == [("submitted", 1, "Mia")]


# AC2


def test_an_approval_names_the_version_the_person_and_the_time(shop: Shop) -> None:
    shop.create()
    change(shop, title="Pay by card")
    submit(shop, version=2)
    made = review(shop, "approve", version=2)
    assert (made["action"], made["version"], made["created_by"]) == ("approved", 2, "Leo")
    assert state(shop) == {
        "status": "approved",
        "approved_version": 2,
        "approved_by": "Leo",
        "approved_at": made["created_at"],
        "approved_by_author": False,
        "submitted_by": None,
        "submitted_at": None,
        "has_history": True,
    }
    assert queue(shop) == {"items": [], "total": 0, "next_cursor": None}
    # A second click, or a second lead.
    assert review(shop, "approve", version=2, status=409)["error"]["code"] == "conflict"
    assert submit(shop, version=2, status=409)["error"]["code"] == "conflict"


# AC3


def test_asking_for_changes_needs_a_comment_and_lasts_until_the_next_submission(shop: Shop) -> None:
    shop.create()
    submit(shop)
    for empty in ("", "  \n "):
        error = review(shop, "request_changes", status=422, comment=empty)["error"]
        assert (error["code"], error["details"][0]["field"]) == ("validation_error", "comment")
    assert state(shop)["status"] == "pending"
    made = review(shop, "request_changes", comment=" Name the card ")
    assert (made["action"], made["comment"]) == ("changes_requested", "Name the card")
    assert state(shop)["status"] == "changes_requested"
    assert waiting(shop) == []
    change(shop, title="Pay with a Visa card")
    assert state(shop)["status"] == "changes_requested"
    submit(shop, version=2)
    assert waiting(shop) == [("TC-1", 2)]


# AC4


@pytest.mark.parametrize("fields", [{"title": "New"}, {"preconditions": "A card"}, {"steps": []}])
def test_changed_content_takes_the_approval_back(shop: Shop, fields: dict[str, object]) -> None:
    approved_case(shop, steps=[step("Pay")])
    before = state(shop)
    case = change(shop, **fields)
    assert case["version"] == 2
    assert case["review"] == before | {"status": "none"}
    assert case["review"]["approved_version"] == 1
    assert history(shop)[0] == ("approved", 1, "Leo")


def test_details_and_saving_the_same_keep_the_approval(shop: Shop) -> None:
    approved_case(shop, steps=[step("Pay")])
    before = state(shop)
    case = change(
        shop, priority="low", kind="automated", status="active", tags=["new"], steps=[step("Pay")]
    )
    assert (case["version"], case["review"]) == (1, before)
    body = {"keys": ["TC-1"], "add": ["bulk"]}
    shop.call("mia", "POST", "/bulk-tags", body)
    shop.call("mia", "POST", "/TC-1/archive")
    shop.call("mia", "POST", "/TC-1/restore")
    assert state(shop) == before


def test_an_edited_shared_step_takes_back_approvals_and_leaves_other_states(shop: Shop) -> None:
    made = make(shop)
    for _ in range(4):
        shop.create(steps=[use(made)])
    shop.create(steps=[step("Own")])
    for key in ("TC-1", "TC-2", "TC-3", "TC-5"):
        shop.call("mia", "POST", f"/{key}/submit-review", {"version": 1})
    for key, decision in (("TC-1", "approve"), ("TC-2", "request_changes"), ("TC-5", "approve")):
        read = shop.call("leo", "GET", f"/{key}")["created_at"]
        body = {"version": 1, "decision": decision, "comment": "Because", "case_created_at": read}
        shop.call("leo", "POST", f"/{key}/reviews", body, 201)
    since = state(shop, "TC-3")["submitted_at"]

    assert edit(shop, made, steps=[step("Another")])["updated_cases"] == 4
    states = {key: state(shop, key) for key in ("TC-1", "TC-2", "TC-3", "TC-4", "TC-5")}
    assert [item["status"] for item in states.values()] == [
        "none",
        "changes_requested",
        "pending",
        "none",
        "approved",  # Does not use it.
    ]
    assert [item["approved_version"] for item in states.values()] == [1, None, None, None, 1]
    # It keeps its place, with the new version.
    assert waiting(shop) == [("TC-3", 2)]
    assert states["TC-3"]["submitted_at"] == since
    # A new name alone is no new version.
    renamed = shop.call("sam", "GET", f"/../shared-steps/{made['id']}")
    edit(shop, renamed, name="Other name")
    assert state(shop, "TC-5")["status"] == "approved"


def test_the_database_refuses_an_approval_of_another_version(shop: Shop) -> None:
    """The last line of defence for a later slice that writes versions in its own way."""
    approved_case(shop)
    with (
        pytest.raises(DBAPIError, match="approval_is_current"),
        shop.world.database.transaction() as session,
    ):
        session.execute(text("UPDATE test_cases SET current_version = 2"))


# AC5


def test_a_waiting_case_that_is_edited_stays_and_an_old_version_is_not_decided(shop: Shop) -> None:
    shop.create()
    submit(shop)
    since = state(shop)["submitted_at"]
    change(shop, title="Pay by card")
    assert waiting(shop) == [("TC-1", 2)]
    assert state(shop)["submitted_at"] == since
    before = shop.actions()
    for decision in ("approve", "request_changes"):
        error = review(shop, decision, status=409)["error"]
        assert error["code"] == "stale_version"
        assert error["message"].startswith("Mia changed TC-1, and it is now at version 2.")
    assert review(shop, "approve", version=3, status=409)["error"]["code"] == "stale_version"
    assert submit(shop, status=409)["error"]["code"] == "stale_version"
    assert (state(shop)["status"], state(shop)["approved_version"]) == ("pending", None)
    assert shop.actions() == before
    review(shop, "approve", version=2)
    assert state(shop)["approved_version"] == 2


TITLE = CaseUpdate(revision=1, title="New")


def test_a_decision_during_an_edit_hears_of_the_new_version(shop: Shop) -> None:
    shop.create()
    submit(shop)
    boss = principal(shop, "boss")
    for decision in ("approve", "request_changes"):
        revision = shop.call("mia", "GET", "/TC-1")["revision"]
        data = CaseUpdate(revision=revision, title=f"Before {decision}")
        answer = while_open(
            shop,
            lambda s, data=data: cases.update_case(s, boss, shop.id, "TC-1", data),  # type: ignore[misc]
            lambda d=decision, v=revision: review(shop, d, version=v, status=409),  # type: ignore[misc]
        )
        assert answer["error"]["code"] == "stale_version"
    assert waiting(shop) == [("TC-1", 3)]


def test_a_decision_during_an_edit_of_a_shared_step_hears_of_the_new_version(shop: Shop) -> None:
    made = make(shop)
    shop.create(steps=[use(made)])
    submit(shop)
    boss = principal(shop, "boss")
    data = SharedStepUpdate.model_validate({"revision": 1, "steps": [step("Other")]})
    answer = while_open(
        shop,
        lambda s: shared_steps.update_shared_step(s, boss, shop.id, made["id"], data),
        lambda: review(shop, "approve", status=409),
    )
    assert answer["error"]["code"] == "stale_version"
    assert waiting(shop) == [("TC-1", 2)]


@pytest.mark.parametrize("how", ["case", "shared step"])
def test_an_edit_during_an_approval_takes_it_back(shop: Shop, how: str) -> None:
    made = make(shop)
    shop.create(steps=[use(made)])
    submit(shop)
    boss = principal(shop, "boss")
    second = {
        "case": lambda: shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "title": "New"}),
        "shared step": lambda: edit(shop, made, steps=[step("Other")]),
    }
    while_open(shop, lambda s: approve_it(s, boss, shop.id, "TC-1"), second[how])
    now = state(shop)
    assert (now["status"], now["approved_version"], now["approved_by"]) == ("none", 1, "Boss")


def test_of_two_decisions_at_once_one_counts(shop: Shop) -> None:
    shop.create()
    submit(shop)
    boss = principal(shop, "boss")
    answer = while_open(
        shop,
        lambda s: approve_it(s, boss, shop.id, "TC-1"),
        lambda: review(shop, "request_changes", status=409),
    )
    assert answer["error"]["code"] == "conflict"
    assert history(shop) == [("approved", 1, "Boss"), ("submitted", 1, "Mia")]


def test_everyone_edits_and_reviews_at_once(shop: Shop) -> None:
    """Real transactions side by side: no deadlock, and no approval of what nobody read."""
    boss, leo = principal(shop, "boss"), principal(shop, "leo")
    made = make(shop)
    keys = [f"AB-{number}" for number in range(3)]
    for key in keys:
        shop.create(key=key, steps=[use(made)])
    barrier = Barrier(6)

    def edit_case(session: Session, turn: int) -> None:
        now = cases.get_case(session, boss, shop.id, keys[turn % 3])
        data = CaseUpdate(revision=now.revision, title=f"Title {turn}")
        cases.update_case(session, boss, shop.id, now.key, data)

    def edit_shared(session: Session, turn: int) -> None:
        now = shared_steps.get_shared_step(session, boss, shop.id, made["id"])
        body = {"revision": now.revision, "steps": [step(f"Text {turn}")]}
        data = SharedStepUpdate.model_validate(body)
        shared_steps.update_shared_step(session, boss, shop.id, made["id"], data)

    def tag(session: Session, turn: int) -> None:
        now = cases.get_case(session, boss, shop.id, keys[-turn % 3])
        data = CaseUpdate(revision=now.revision, tags=[f"tag {turn}"])
        cases.update_case(session, boss, shop.id, now.key, data)

    def submit_it(session: Session, turn: int) -> None:
        now = cases.get_case(session, leo, shop.id, keys[turn % 3])
        reviews.submit_review(session, leo, shop.id, now.key, ReviewSubmit(version=now.version))

    def approve(session: Session, turn: int) -> None:
        approve_it(session, leo, shop.id, keys[turn % 3])

    def run(work: Callable[[Session, int], None]) -> int:
        done = 0
        barrier.wait()
        for turn in range(400):
            try:
                with shop.world.database.transaction() as session:
                    work(session, turn)
                    done += 1
            except AppError:
                pass  # Someone else was first, and it says so.
            if done == 15:
                break
        return done

    works = [edit_case, edit_shared, tag, submit_it, approve, approve]
    with ThreadPoolExecutor(6) as pool:
        done = [future.result(120) for future in [pool.submit(run, work) for work in works]]
    # The two who approve compete for the same few, so one of them may get none.
    assert all([*done[:4], sum(done[4:])]), done
    with shop.world.database.transaction() as session:
        # What is approved now is the last thing that happened to the case.
        wrong = session.scalar(
            text(
                "SELECT count(*) FROM test_cases c WHERE (review_status = 'approved')"
                " <> EXISTS (SELECT FROM test_case_reviews r WHERE r.test_case_id = c.id"
                " AND r.action = 'approved' AND r.version = c.current_version)"
            )
        )
    assert wrong == 0


def test_an_approval_never_lands_on_another_case_with_the_same_key(shop: Shop) -> None:
    old = shop.create(key="TC-1")
    shop.call("leo", "DELETE", "/TC-1", status=204)
    new = shop.create(key="TC-1", title="Something else")
    submit(shop)
    error = review(shop, "approve", status=409, case_created_at=old["created_at"])["error"]
    assert error["code"] == "stale_version"
    assert "now another test case" in error["message"]
    # Old clients cannot leave out which case they mean.
    error = review(shop, "approve", status=422, case_created_at=None)["error"]
    assert error["details"][0]["field"] == "case_created_at"
    assert state(shop)["status"] == "pending"
    review(shop, "approve", case_created_at=new["created_at"])


def test_a_case_with_a_reused_key_is_not_submitted_or_taken_back(shop: Shop) -> None:
    old = {"case_created_at": shop.create(key="TC-1")["created_at"]}
    shop.call("leo", "DELETE", "/TC-1", status=204)
    new = {"case_created_at": shop.create(key="TC-1", title="Something else")["created_at"]}

    error = submit(shop, status=409, **old)["error"]
    assert (error["code"], "now another test case" in error["message"]) == ("stale_version", True)
    assert (state(shop)["status"], history(shop)) == ("none", [])
    submit(shop, **new)

    error = shop.error("mia", "POST", "/TC-1/withdraw-review", old, 409)
    assert (error["code"], "now another test case" in error["message"]) == ("stale_version", True)
    assert state(shop)["status"] == "pending"
    assert shop.call("mia", "POST", "/TC-1/withdraw-review", new)["review"]["status"] == "none"


# AC7


def test_the_queue_is_in_order_and_leaves_out_archived_cases(shop: Shop) -> None:
    read = {"case_created_at": shop.create()["created_at"]}
    for _ in range(3):
        shop.create()
    for key in ("TC-3", "TC-1", "TC-4"):
        shop.call("mia", "POST", f"/{key}/submit-review", {"version": 1})
    assert [key for key, _ in waiting(shop)] == ["TC-3", "TC-1", "TC-4"]
    shop.call("mia", "POST", "/TC-1/archive")
    assert [key for key, _ in waiting(shop)] == ["TC-3", "TC-4"]
    assert queue(shop)["total"] == 2
    for path, body in (
        ("submit-review", {"version": 1}),
        ("withdraw-review", None),
        ("reviews", {"version": 1, "decision": "comment", "comment": "Hm"}),
        ("reviews", {"version": 1, "decision": "approve"} | read),
    ):
        assert "archived" in shop.error("leo", "POST", f"/TC-1/{path}", body, 409)["message"]
    shop.call("mia", "POST", "/TC-1/restore")
    assert [key for key, _ in waiting(shop)] == ["TC-3", "TC-1", "TC-4"]


def fill_queue(shop: Shop, count: int) -> None:
    """Every two of them were submitted at the same moment."""
    with shop.world.database.transaction() as session:
        add_many_cases(session, shop.id, count)
        session.execute(
            text(
                "UPDATE test_cases SET review_status = 'pending', submitted_by_ref = 'user:1',"
                " submitted_at = now() - (id / 2) * interval '1 minute'"
            )
        )


def test_pages_of_the_queue_miss_nothing_while_it_changes(shop: Shop) -> None:
    fill_queue(shop, 25)
    seen: list[str] = []
    cursor = ""
    while True:
        page = queue(shop, f"?limit=4{cursor}")
        assert len(page["items"]) <= 4
        seen += [item["key"] for item in page["items"]]
        if len(seen) == 8:  # Gone, but the next page starts after it all the same.
            read = shop.call("leo", "GET", f"/{seen[-1]}")
            body = {"version": 1, "decision": "approve", "case_created_at": read["created_at"]}
            shop.call("leo", "POST", f"/{seen[-1]}/reviews", body, 201)
        if page["next_cursor"] is None:
            break
        cursor = f"&cursor={page['next_cursor']}"
    assert seen == sorted(seen, key=lambda key: (-(int(key[3:]) // 2), int(key[3:])))
    assert len(set(seen)) == len(seen) == 25
    assert page["total"] == 24


@pytest.mark.parametrize("query", ["?limit=0", "?limit=101", "?cursor=nonsense"])
def test_settings_of_the_queue_are_checked(shop: Shop, query: str) -> None:
    shop.call("sam", "GET", f"/../reviews/queue{query}", status=422)


# AC8


def test_everything_in_a_review_is_listed_newest_first(shop: Shop) -> None:
    shop.create()
    assert history(shop) == []
    review(shop, "comment", comment="Before\r\nanything")
    submit(shop, comment="Look")
    change(shop, title="New")
    review(shop, "comment", who="mia", comment="Fixed a typo", version=2)
    review(shop, "comment", comment="About the first one", version=1)
    assert state(shop)["status"] == "pending"
    review(shop, "approve", version=2, comment="Good")
    assert history(shop) == [
        ("approved", 2, "Leo"),
        ("commented", 1, "Leo"),
        ("commented", 2, "Mia"),
        ("submitted", 1, "Mia"),
        ("commented", 1, "Leo"),
    ]
    rows = shop.call("sam", "GET", "/TC-1/reviews")
    assert [row["comment"] for row in rows][::4] == ["Good", "Before\nanything"]
    assert [row["by_author"] for row in rows] == [False, False, True, True, False]
    # An approved case can still be commented on, and it stays approved.
    review(shop, "comment", version=2)
    assert state(shop)["status"] == "approved"


@pytest.mark.parametrize(
    "body",
    [
        {"version": 1, "decision": "comment"},
        {"version": 1, "decision": "comment", "comment": "x" * 2001},
        {"version": 1, "decision": "reject", "comment": "x"},
        {"version": 1, "decision": "comment", "comment": "x", "extra": 1},
        {"decision": "comment", "comment": "x"},
    ],
)
def test_a_review_that_breaks_the_rules_is_refused(shop: Shop, body: dict[str, object]) -> None:
    shop.create()
    assert shop.error("leo", "POST", "/TC-1/reviews", body, 422)["code"] == "validation_error"
    assert history(shop) == []


@pytest.mark.parametrize("version", [0, 2, 10**12])
def test_a_comment_needs_a_version_that_exists(shop: Shop, version: int) -> None:
    shop.create()
    review(shop, "comment", version=version, status=404)
    submit(shop, comment="x" * 2000)


@pytest.mark.parametrize(
    "change", ["UPDATE test_case_reviews SET comment = 'Other'", "DELETE FROM test_case_reviews"]
)
def test_nothing_in_the_history_can_be_changed(shop: Shop, change: str) -> None:
    approved_case(shop)
    with (
        pytest.raises(DBAPIError, match="never changes"),
        shop.world.database.transaction() as session,
    ):
        session.execute(text(change))
    row = shop.call("sam", "GET", "/TC-1/reviews")[0]
    for method in ("PATCH", "DELETE", "PUT"):
        shop.call("boss", method, f"/TC-1/reviews/{row['id']}", {"comment": "Other"}, 404)


# AC9


def test_a_waiting_case_can_be_taken_back(shop: Shop) -> None:
    approved_case(shop)
    error = shop.error("mia", "POST", "/TC-1/withdraw-review", None, 409)
    assert error["code"] == "conflict"
    change(shop, title="New")
    submit(shop, version=2)
    case = shop.call("mia", "POST", "/TC-1/withdraw-review")
    assert (case["review"]["status"], case["review"]["approved_version"]) == ("none", 1)
    assert waiting(shop) == []
    assert history(shop)[0] == ("withdrawn", 2, "Mia")
    review(shop, "approve", version=2, status=409)


# AC10


@pytest.mark.parametrize("name", ["sam", "mia", "leo", "boss"])
def test_what_each_role_can_do(shop: Shop, name: str) -> None:
    read = {"case_created_at": shop.create()["created_at"]}
    for path in ("/TC-1/reviews", "/../reviews/queue"):
        shop.call(name, "GET", path)
    comment = {"version": 1, "decision": "comment", "comment": "Hm"}
    calls: list[tuple[str, object, int, tuple[str, ...]]] = [
        ("submit-review", {"version": 1}, 200, ("mia", "leo", "boss")),
        ("withdraw-review", None, 200, ("mia", "leo", "boss")),
        ("reviews", comment, 201, ("mia", "leo", "boss")),
        ("reviews", comment | {"decision": "request_changes"}, 201, ("leo", "boss")),
        ("reviews", comment | {"decision": "approve"} | read, 201, ("leo", "boss")),
    ]
    allowed = 0
    for path, body, status, names in calls:
        if status == 201 and state(shop)["status"] != "pending":
            submit(shop, who="boss")
        if name in names:
            allowed += 1
            shop.call(name, "POST", f"/TC-1/{path}", body, status)
        else:
            assert shop.error(name, "POST", f"/TC-1/{path}", body, 403)["code"] == "forbidden"
    assert allowed == {"sam": 0, "mia": 3}.get(name, 5)


@pytest.mark.parametrize("how", ["removed", "viewer"])
def test_nobody_decides_after_losing_the_right_while_waiting(shop: Shop, how: str) -> None:
    shop.create()
    submit(shop)
    boss, leo = principal(shop, "boss"), principal(shop, "leo").user.id

    def first(session: Session) -> None:
        cases.lock_case(session, boss, shop.id, "TC-1")
        if how == "removed":
            projects.remove_member(session, boss, shop.id, leo)
        else:
            projects.change_member_role(session, boss, shop.id, leo, Role.VIEWER)

    status = 404 if how == "removed" else 403
    while_open(shop, first, lambda: review(shop, "approve", status=status))
    assert state(shop)["status"] == "pending"


# AC11


@pytest.mark.parametrize("kind", ["ci", "agent"])
@pytest.mark.parametrize("role", ["qa_lead", "qa_engineer"])
def test_a_token_never_approves(shop: Shop, kind: str, role: str) -> None:
    shop.create()
    submit(shop)
    raw = make_token(shop.world, shop.id, "helper", role=role, kind=kind)[1]
    shop.headers["token"] = {"Authorization": f"Bearer {raw}"}
    before = len(shop.world.audit())
    error = review(shop, "approve", who="token", status=403)["error"]
    if role == "qa_lead":
        assert error["message"] == "Only a signed-in person can approve a case."
    assert state(shop)["status"] == "pending"
    assert len(shop.world.audit()) == before
    assert review(shop, "comment", who="token")["created_by"].startswith("helper (")
    review(shop, "request_changes", who="token", status=201 if role == "qa_lead" else 403)
    assert state(shop)["status"] == ("changes_requested" if role == "qa_lead" else "pending")


# AC12


def test_a_lead_may_approve_their_own_text_and_it_says_so(shop: Shop) -> None:
    shop.create("leo")
    submit(shop)
    assert review(shop, "approve")["by_author"] is True
    assert state(shop)["approved_by_author"] is True
    # Still about the approved version, whoever writes the next one.
    change(shop, title="By Mia")
    assert state(shop)["approved_by_author"] is True
    submit(shop, version=2)
    review(shop, "approve", version=2)
    assert state(shop)["approved_by_author"] is False


# AC13


def test_outsiders_and_other_projects_see_nothing(shop: Shop) -> None:
    approve = {"version": 1, "decision": "approve", "case_created_at": shop.create()["created_at"]}
    submit(shop)
    other = shop.world.project("other", eve=Role.ADMIN, mia=Role.QA_LEAD)
    shop.headers["eve"] = shop.world.login("eve")
    calls: list[tuple[str, str, object]] = [
        ("GET", "/../reviews/queue", None),
        ("GET", "/TC-1/reviews", None),
        ("POST", "/TC-1/submit-review", {"version": 1}),
        ("POST", "/TC-1/withdraw-review", None),
        ("POST", "/TC-1/reviews", approve),
    ]
    for method, path, body in calls:
        assert shop.error("eve", method, path, body, 404)["message"] == "Project not found."
    # The same key in a project of her own is another case, which is not there.
    shop.project_url = f"/api/v1/projects/{other}"
    shop.url = f"{shop.project_url}/test-cases"
    assert shop.call("eve", "GET", "/../reviews/queue")["total"] == 0
    for method, path, body in calls[1:]:
        error = shop.error("eve", method, path, body, 404)
        # The app says that a case was deleted when it gets this code, and only then.
        assert (error["code"], error["message"]) == ("case_not_found", "Test case not found.")


def test_each_action_is_audited_once_and_raises_no_revision(shop: Shop) -> None:
    before = shop.create()
    submit(shop, comment="Secret plan")
    shop.call("mia", "POST", "/TC-1/withdraw-review")
    submit(shop)
    review(shop, "comment")
    review(shop, "request_changes")
    submit(shop)
    review(shop, "approve")
    rows = shop.world.audit()[1:]
    assert [(row.action, row.actor_ref) for row in rows] == [
        ("test_case.submit_review", "user:3"),
        ("test_case.withdraw_review", "user:3"),
        ("test_case.submit_review", "user:3"),
        ("test_case.comment", "user:2"),
        ("test_case.request_changes", "user:2"),
        ("test_case.submit_review", "user:3"),
        ("test_case.approve", "user:2"),
    ]
    assert all(row.changes_json == {"key": "TC-1", "version": 1} for row in rows)
    assert {(row.project_id, row.entity_type, row.entity_id) for row in rows} == {
        (shop.id, "test_case", "1")
    }
    after = shop.call("sam", "GET", "/TC-1")
    assert after | {"review": None} == before | {"review": None}


def test_nothing_is_saved_without_its_audit_row(
    shop: Shop, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop.create()
    submit(shop)

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("audit failed")

    with monkeypatch.context() as patch:
        patch.setattr("tms.core.audit.record", fail)
        review(shop, "approve", status=500)
        shop.call("mia", "POST", "/TC-1/withdraw-review", None, 500)
    assert state(shop)["status"] == "pending"
    assert history(shop) == [("submitted", 1, "Mia")]


# Deleting, reading and the migration


@pytest.mark.parametrize("how", ["comment", "submit", "withdraw", "request_changes", "approve"])
def test_a_case_with_reviews_is_never_deleted(shop: Shop, how: str) -> None:
    assert shop.create()["review"]["has_history"] is False
    if how != "comment":
        submit(shop)
    if how == "withdraw":
        shop.call("mia", "POST", "/TC-1/withdraw-review")
    elif how != "submit":
        review(shop, how)
    before = history(shop)
    assert state(shop)["has_history"] is True
    for archived in (False, True):
        if archived:
            shop.call("mia", "POST", "/TC-1/archive")
        error = shop.error("boss", "DELETE", "/TC-1", None, 409)
        assert error["code"] == "conflict"
        assert "review history" in error["message"]
        assert "Archive it instead" in error["message"]
    assert history(shop) == before
    assert "delete" not in shop.actions()


@pytest.mark.parametrize("how", ["comment", "submit"])
def test_a_review_at_the_moment_of_the_delete_is_kept(shop: Shop, how: str) -> None:
    shop.create()
    mia = principal(shop, "mia")
    comment = ReviewCreate(version=1, decision="comment", comment="Hm")
    works: dict[str, Callable[[Session], object]] = {
        "comment": lambda s: reviews.add_review(s, mia, shop.id, "TC-1", comment),
        "submit": lambda s: reviews.submit_review(s, mia, shop.id, "TC-1", ReviewSubmit(version=1)),
    }
    error = while_open(shop, works[how], lambda: shop.error("boss", "DELETE", "/TC-1", None, 409))
    assert "review history" in error["message"]
    assert len(history(shop)) == 1


def test_a_review_during_the_delete_finds_no_case(shop: Shop) -> None:
    shop.create()
    boss = principal(shop, "boss")
    while_open(
        shop,
        lambda s: cases.delete_case(s, boss, shop.id, "TC-1"),
        lambda: submit(shop, status=404),
    )


@pytest.mark.parametrize("version", [-1, 0, 9])
def test_a_version_that_never_was_is_not_blamed_on_anyone(shop: Shop, version: int) -> None:
    shop.create()
    submit(shop)
    for answer in (
        submit(shop, version, 409),
        review(shop, "approve", version, 409),
        review(shop, "request_changes", version, 409),
    ):
        assert answer["error"]["code"] == "stale_version"
        assert answer["error"]["message"] == (
            f"TC-1 has no version {version}. It is at version 1. Nothing was saved."
        )


@pytest.mark.parametrize("path", ["/TC-1", "/TC-1/reviews", "/../reviews/queue"])
@pytest.mark.parametrize("what", ["approve", "edit", "delete", "submit"])
def test_a_read_fits_together_whenever_a_change_gets_in_between(
    shop: Shop, path: str, what: str
) -> None:
    boss = principal(shop, "boss")
    changes: dict[str, Callable[[Session], object]] = {
        "approve": lambda s: reviews.add_review(
            s, boss, shop.id, "TC-1", approval(s, boss, shop.id, "TC-1")
        ),
        "edit": lambda s: cases.update_case(s, boss, shop.id, "TC-1", TITLE),
        "delete": lambda s: cases.delete_case(s, boss, shop.id, "TC-1"),
        "submit": lambda s: reviews.submit_review(
            s, boss, shop.id, "TC-1", ReviewSubmit(version=1)
        ),
    }
    number, happened = 0, True
    while happened:
        number += 1
        with shop.world.database.transaction() as session:
            session.execute(text("TRUNCATE test_cases, deleted_test_case_keys CASCADE"))
        shop.create(key="TC-1")
        if what in ("approve", "edit"):  # A case with reviews cannot be deleted.
            submit(shop)

        def change_it() -> None:
            with shop.world.database.transaction() as session:
                session.execute(text("SET LOCAL lock_timeout = '2s'"))
                changes[what](session)

        with after_statement(number, change_it) as was_changed:
            response = shop.world.client.get(shop.url_of(path), headers=shop.headers["sam"])
            happened = was_changed()
        answer = response.json()
        if response.status_code == 404:
            assert (what, answer["error"]["message"]) == ("delete", "Test case not found.")
            continue
        assert response.status_code == 200, f"after statement {number}: {response.text}"
        if path == "/TC-1":
            now = answer["review"]
            shown = (answer["version"], now["status"], now["approved_by"], now["has_history"])
            before = (1, "pending", None, True)
            if what in ("delete", "submit"):
                before = (1, "none", None, False)
            after = {
                "approve": (1, "approved", "Boss", True),
                "edit": (2, "pending", None, True),
                "submit": (1, "pending", None, True),
            }
            assert shown in (before, after.get(what))
        elif path == "/TC-1/reviews":
            assert [row["action"] for row in answer] in (
                [["submitted"], ["approved", "submitted"]]
                if what in ("approve", "edit")
                else [[], ["submitted"]]
            )
        else:
            assert answer["total"] == len(answer["items"])
            if answer["items"]:
                item = answer["items"][0]
                assert (item["version"], item["title"]) in ((1, "Pay"), (2, "New"))
    assert number > 3


def test_cases_from_before_are_not_reviewed_and_the_way_back_keeps_them() -> None:
    url = database_url("_migrations")
    create_database(url, replace=True)
    config = alembic_config(url)
    command.upgrade(config, "s04")
    engine = create_engine(url)
    with engine.begin() as connection:
        for statement in (
            "INSERT INTO projects (name, slug) VALUES ('P', 'p')",
            "INSERT INTO test_cases (project_id, key_code, title, priority, kind, status,"
            " is_archived, current_version, revision, created_by_ref, updated_by_ref,"
            " search_title, search_body) VALUES (1, 'TC-1', 'Pay', 'low', 'manual', 'draft',"
            " false, 1, 1, 'user:1', 'user:1', '', '')",
            "INSERT INTO test_case_versions (project_id, test_case_id, version, title,"
            " preconditions, steps_json, created_by_ref)"
            " VALUES (1, 1, 1, 'Pay', '', '[]', 'user:1')",
        ):
            connection.execute(text(statement))
        before = connection.execute(text("SELECT * FROM test_cases")).mappings().all()
    command.upgrade(config, "s05")
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT review_status FROM test_cases")) == "none"
        connection.execute(
            text(
                "INSERT INTO test_case_reviews (project_id, test_case_id, version, action, comment,"
                " actor_ref) VALUES (1, 1, 1, 'submitted', '', 'user:1')"
            )
        )
    command.downgrade(config, "s04")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT * FROM test_cases")).mappings().all() == before
        assert "test_case_reviews" not in inspect(connection).get_table_names()
    command.upgrade(config, "head")
    engine.dispose()
