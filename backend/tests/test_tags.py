"""Slice S03: tags on cases, the tag manager and changing many cases at once."""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from tests.conftest import Shop, after_statement, wait_until_blocked
from tests.test_mcp import make_token
from tms.access import Role, UserPrincipal, lock_project
from tms.core import audit
from tms.core.errors import AppError
from tms.features.accounts.models import User
from tms.features.cases import service as cases
from tms.features.cases.schemas import CaseCreate, CaseUpdate
from tms.features.projects import service as projects
from tms.features.tags import service as tags
from tms.features.tags.schemas import BulkTags


def tag_id(shop: Shop, name: str) -> int:
    return next(int(tag["id"]) for tag in shop.tags("sam") if tag["name"] == name)


def names(shop: Shop) -> dict[str, int]:
    return {tag["name"]: tag["case_count"] for tag in shop.tags("sam")}


def bulk(shop: Shop, keys: list[str], status: int = 200, name: str = "mia", **body: object) -> Any:
    return shop.call(name, "POST", "/bulk-tags", {"keys": keys} | body, status)


def tags_of(shop: Shop, key: str) -> list[str]:
    found: list[str] = shop.call("sam", "GET", f"/{key}")["tags"]
    return found


def numbers(shop: Shop, key: str) -> tuple[int, int]:
    case = shop.call("sam", "GET", f"/{key}")
    return case["revision"], case["version"]


# AC10


def test_a_tag_is_written_one_way_and_never_makes_a_version(shop: Shop) -> None:
    made = shop.create(tags=["  Smoke   Test ", "smoke test", "E\u0301T\u00c9"])
    earlier = made["updated_at"]
    assert (made["tags"], made["version"], made["revision"]) == (["smoke test", "été"], 1, 1)
    change = {"revision": 1, "tags": ["Payments", "smoke test"]}
    changed = shop.call("mia", "PATCH", "/TC-1", change)
    assert changed["tags"] == ["payments", "smoke test"]
    assert (changed["version"], changed["revision"]) == (1, 2)
    assert (changed["updated_by"], changed["is_archived"]) == ("Mia", False)
    assert changed["updated_at"] > earlier
    assert changed == shop.call("sam", "GET", "/TC-1")
    # A tag that nobody uses any more stays in the list.
    assert names(shop) == {"payments": 1, "smoke test": 1, "été": 0}

    # Saving the same tags again, in another order and with other capitals, writes nothing.
    before = shop.world.audit()
    same = shop.call("mia", "PATCH", "/TC-1", {"revision": 2, "tags": ["SMOKE TEST", "payments"]})
    assert same == changed
    assert len(shop.world.audit()) == len(before)
    # Leaving tags out keeps them, and an empty list removes them all.
    kept = shop.call("mia", "PATCH", "/TC-1", {"revision": 2, "title": "Pay now"})
    assert (kept["tags"], kept["version"]) == (["payments", "smoke test"], 2)
    assert shop.call("mia", "PATCH", "/TC-1", {"revision": 3, "tags": []})["tags"] == []


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("", "needs a name"),
        ("  ", "needs a name"),
        ("a,b", "comma"),
        ("x" * 51, "at most 50"),
        ("a\x00b", "cannot be stored"),
    ],
)
def test_a_name_that_is_not_a_tag_is_refused_with_the_reason(
    shop: Shop, value: str, reason: str
) -> None:
    shop.create()
    for path, method, body in (
        ("", "POST", {"title": "Pay", "tags": [value]}),
        ("/TC-1", "PATCH", {"revision": 1, "tags": [value]}),
        ("/bulk-tags", "POST", {"keys": ["TC-1"], "add": [value]}),
        ("/../tags", "POST", {"name": value}),
    ):
        error = shop.error("mia", method, path, body, 422)
        assert reason in error["details"][0]["message"], path
    assert names(shop) == {}


def test_a_case_has_at_most_twenty_tags(shop: Shop) -> None:
    twenty = [f"t{number:02}" for number in range(20)]
    shop.create(tags=twenty)
    shop.create(tags=["other"])
    error = shop.error("mia", "PATCH", "/TC-1", {"revision": 1, "tags": [*twenty, "more"]}, 422)
    assert error["details"][0]["field"] == "tags"
    before = len(shop.world.audit())
    error = bulk(shop, ["TC-1", "TC-2"], 422, add=["more"])["error"]
    assert "TC-1 would have 21 tags" in error["message"]
    assert "Nothing was changed" in error["message"]
    assert (tags_of(shop, "TC-2"), len(shop.world.audit())) == (["other"], before)
    # Taking one off in the same change makes room.
    assert bulk(shop, ["TC-1"], add=["more"], remove=["t00"])["changed"] == 1


# AC11


def test_many_cases_change_at_once(shop: Shop) -> None:
    for number in range(30):
        shop.create(tags=["smoke"] if number < 2 else ["old"])
    keys = [f"TC-{number}" for number in range(1, 31)]
    before = len(shop.world.audit())
    moments = [shop.call("sam", "GET", f"/{key}")["updated_at"] for key in ("TC-1", "TC-3")]
    assert bulk(shop, [*keys, " tc-1 "], add=["Smoke"], name="leo")["changed"] == 28
    # Only what changed counts as changed, by whoever did it.
    same, moved = (shop.call("sam", "GET", f"/{key}") for key in ("TC-1", "TC-3"))
    assert (same["updated_at"], same["updated_by"]) == (moments[0], "Mia")
    assert moved["updated_at"] > moments[1]
    assert moved["updated_by"] == "Leo"
    assert names(shop) == {"old": 28, "smoke": 30}
    rows = shop.world.audit()[before:]
    assert [row.action for row in rows] == ["test_case.update"] * 28
    assert numbers(shop, "TC-1") == (1, 1)
    assert numbers(shop, "TC-3") == (2, 1)
    # Doing it again writes nothing.
    assert bulk(shop, keys, add=["smoke"]) == {"changed": 0, "unchanged": 30}
    assert len(shop.world.audit()) == before + 28
    answer = bulk(shop, ["TC-3", "TC-4"], add=["new"], remove=["old", "never seen"])
    assert answer == {"changed": 2, "unchanged": 0}
    assert tags_of(shop, "TC-3") == ["new", "smoke"]
    # Only to be removed is no reason to make a tag.
    assert "never seen" not in names(shop)


def test_a_bulk_change_is_done_for_all_or_for_none(shop: Shop) -> None:
    for _ in range(3):
        shop.create(tags=["old"])
    shop.call("mia", "POST", "/TC-2/archive")
    before = len(shop.world.audit())
    missing = bulk(shop, ["TC-1", "TC-9"], 404, add=["new"])["error"]["message"]
    assert missing == "Test case not found: TC-9. Nothing was changed."
    archived = bulk(shop, ["TC-1", "TC-2"], 409, add=["new"])["error"]["message"]
    assert "TC-2. Nothing was changed." in archived
    bulk(shop, ["TC-1"], 422)
    bulk(shop, ["TC-1"], 422, add=["a"], remove=["A"])
    bulk(shop, [], 422, add=["new"])
    bulk(shop, ["TC-1"] * 501, 422, add=["new"])
    assert (names(shop), len(shop.world.audit())) == ({"old": 3}, before)


# AC12 and AC13


def test_a_rename_shows_on_every_case(shop: Shop) -> None:
    shop.create(tags=["smoke", "alpha"])
    shop.create(tags=["smoke"])
    shop.create(tags=["payments"])
    shop.call("mia", "POST", "/TC-2/archive")
    smoke = tag_id(shop, "smoke")
    before = len(shop.world.audit())
    renamed = shop.tags("leo", "PATCH", f"/{smoke}", {"name": " Zebra  Test "})
    assert renamed == {"id": smoke, "name": "zebra test", "case_count": 2}
    assert tags_of(shop, "TC-1") == ["alpha", "zebra test"]
    assert tags_of(shop, "TC-2") == ["zebra test"]
    assert (numbers(shop, "TC-1"), numbers(shop, "TC-3")) == ((2, 1), (1, 1))
    assert shop.call("sam", "GET", "/search?tags=smoke")["total"] == 0
    assert shop.call("sam", "GET", "/search?tags=zebra%20test")["total"] == 1
    rows = [(row.action, row.changes_json) for row in shop.world.audit()[before:]]
    assert rows == [
        ("tag.rename", {"name": {"from": "smoke", "to": "zebra test"}}),
        (
            "test_case.update",
            {"key": "TC-1", "tags": {"from": ["alpha", "smoke"], "to": ["alpha", "zebra test"]}},
        ),
        ("test_case.update", {"key": "TC-2", "tags": {"from": ["smoke"], "to": ["zebra test"]}}),
    ]
    # The same name again, written differently, changes nothing.
    assert shop.tags("leo", "PATCH", f"/{smoke}", {"name": "ZEBRA test"}) == renamed
    assert len(shop.world.audit()) == before + 3
    error = shop.call("leo", "PATCH", f"/../tags/{smoke}", {"name": "Payments"}, 409)["error"]
    assert "already has the tag payments" in error["message"]
    assert error["details"][0]["field"] == "name"
    assert names(shop) == {"alpha": 1, "payments": 1, "zebra test": 2}
    shop.tags("leo", "PATCH", "/999", {"name": "x"}, 404)


def test_an_open_editor_hears_of_a_rename(shop: Shop) -> None:
    shop.create(tags=["smoke"])
    shop.tags("leo", "PATCH", f"/{tag_id(shop, 'smoke')}", {"name": "fast"})
    old = {"revision": 1, "tags": ["smoke", "mine"]}
    error = shop.error("mia", "PATCH", "/TC-1", old, 409)
    assert error["code"] == "stale_revision"
    assert "Leo" in error["message"]
    assert names(shop) == {"fast": 1}


def test_a_used_tag_is_deleted_only_after_confirming(shop: Shop) -> None:
    for _ in range(12):
        shop.create(tags=["smoke", "keep"])
    shop.call("mia", "POST", "/TC-12/archive")
    smoke = tag_id(shop, "smoke")
    before = len(shop.world.audit())
    error = shop.call("leo", "DELETE", f"/../tags/{smoke}", None, 409)["error"]
    assert error["message"].startswith("12 cases have this tag.")
    assert (names(shop), len(shop.world.audit())) == ({"keep": 12, "smoke": 12}, before)

    shop.tags("leo", "DELETE", f"/{smoke}?remove_from_cases=true", status=204)
    assert names(shop) == {"keep": 12}
    assert (tags_of(shop, "TC-1"), tags_of(shop, "TC-12")) == (["keep"], ["keep"])
    assert (numbers(shop, "TC-1"), numbers(shop, "TC-12")) == ((2, 1), (3, 1))
    rows = shop.world.audit()[before:]
    assert [row.action for row in rows] == ["tag.delete"] + ["test_case.update"] * 12
    assert rows[1].changes_json["tags"] == {"from": ["keep", "smoke"], "to": ["keep"]}
    shop.tags("leo", "DELETE", f"/{smoke}", status=404)

    shop.tags("mia", "POST", body={"name": "unused"}, status=201)
    shop.tags("leo", "DELETE", f"/{tag_id(shop, 'unused')}", status=204)
    shop.create(tags=["one"])
    error = shop.call("leo", "DELETE", f"/../tags/{tag_id(shop, 'one')}", None, 409)["error"]
    assert error["message"].startswith("1 case has this tag.")


def test_deleting_a_case_leaves_its_tags(shop: Shop) -> None:
    shop.create(tags=["smoke"])
    shop.call("leo", "DELETE", "/TC-1", status=204)
    assert names(shop) == {"smoke": 0}


def test_a_tag_is_made_once(shop: Shop) -> None:
    assert shop.tags("mia", "POST", body={"name": "Smoke"}, status=201)["name"] == "smoke"
    error = shop.call("mia", "POST", "/../tags", {"name": "SMOKE"}, 409)["error"]
    assert error["details"][0]["field"] == "name"
    assert shop.actions() == ["tag.create"]


# AC14 and AC15


def token(shop: Shop, role: str) -> dict[str, str]:
    raw = make_token(shop.world, shop.id, f"ci-{role}".replace("_", "-"), role=role, kind="ci")[1]
    return {"Authorization": f"Bearer {raw}"}


def test_each_role_changes_only_what_it_may(shop: Shop) -> None:
    shop.create(tags=["smoke"])
    smoke = tag_id(shop, "smoke")
    shop.headers |= {
        "viewer token": token(shop, "viewer"),
        "engineer token": token(shop, "qa_engineer"),
        "lead token": token(shop, "qa_lead"),
    }
    writes: list[tuple[str, str, object]] = [
        ("POST", "/../tags", {"name": "smoke"}),
        ("POST", "/bulk-tags", {"keys": ["TC-1"], "add": ["smoke"]}),
        ("PATCH", f"/../tags/{smoke}", {"name": "smoke"}),
        ("DELETE", f"/../tags/{smoke}", None),
    ]
    expected = {
        "sam": (403, 403, 403, 403),
        "viewer token": (403, 403, 403, 403),
        "mia": (409, 200, 403, 403),
        "engineer token": (409, 200, 403, 403),
        "leo": (409, 200, 200, 409),
        "boss": (409, 200, 200, 409),
        "lead token": (409, 200, 200, 403),
    }
    before = len(shop.world.audit())
    for name, statuses in expected.items():
        assert len(shop.tags(name)) == 1
        assert shop.call(name, "GET", "/search?tags=smoke")["total"] == 1
        for (method, path, body), status in zip(writes, statuses, strict=True):
            shop.call(name, method, path, body, status)
    assert len(shop.world.audit()) == before


def test_tags_of_another_project_do_not_exist_here(shop: Shop) -> None:
    other = shop.world.project("other", leo=Role.ADMIN)
    url = f"/api/v1/projects/{other}"
    leo = shop.headers["leo"]
    shop.create(tags=["smoke"])
    made = shop.world.client.post(
        f"{url}/test-cases", json={"title": "Theirs", "key": "OT-1", "tags": ["smoke"]}, headers=leo
    )
    assert made.status_code == 201  # The same name is a tag of its own there.
    ours = tag_id(shop, "smoke")
    for method, body in (("PATCH", {"name": "x"}), ("DELETE", None)):
        answer = shop.world.client.request(
            method, f"{url}/tags/{ours}?remove_from_cases=true", json=body, headers=leo
        )
        assert answer.json()["error"]["message"] == "Tag not found."
    assert "OT-1" in bulk(shop, ["TC-1", "OT-1"], 404, add=["x"])["error"]["message"]
    shop.tags("leo", "DELETE", f"/{ours}?remove_from_cases=true", status=204)
    theirs = shop.world.client.get(f"{url}/tags", headers=leo).json()
    assert [(tag["name"], tag["case_count"]) for tag in theirs] == [("smoke", 1)]
    assert shop.world.client.get(f"{url}/tags", headers=shop.headers["sam"]).status_code == 404


# AC16


def test_every_change_is_logged_with_its_actor(shop: Shop) -> None:
    shop.headers["ci"] = token(shop, "qa_engineer")
    shop.create("ci", tags=["b", "a"])
    shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "title": "New", "tags": ["a", "c"]})
    rows = [row for row in shop.world.audit() if row.entity_type in ("tag", "test_case")]
    assert [(row.action, row.actor_ref.split(":")[0]) for row in rows] == [
        ("tag.create", "ci"),
        ("tag.create", "ci"),
        ("test_case.create", "ci"),
        ("tag.create", "user"),
        ("test_case.update", "user"),
    ]
    assert rows[2].changes_json["tags"] == ["a", "b"]
    changes = rows[4].changes_json
    assert changes["tags"] == {"from": ["a", "b"], "to": ["a", "c"]}
    assert changes["version"] == {"from": 1, "to": 2}
    with shop.world.database.transaction() as session:
        stored = session.execute(
            text("SELECT DISTINCT project_id, entity_id FROM audit_logs WHERE action LIKE :a"),
            {"a": "test_case.%"},
        ).all()
        case = session.scalar(text("SELECT id FROM test_cases"))
    assert [tuple(row) for row in stored] == [(shop.id, str(case))]


@pytest.mark.parametrize("what", ["bulk", "rename", "delete", "create"])
def test_a_change_that_cannot_be_logged_is_not_made(
    shop: Shop, monkeypatch: pytest.MonkeyPatch, what: str
) -> None:
    shop.create(tags=["smoke"])
    boss = principal(shop, "boss")
    smoke = tag_id(shop, "smoke")

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("The log is full")

    monkeypatch.setattr(audit, "record" if what == "create" else "record_many", fail)
    work: dict[str, Callable[[Session], object]] = {
        "bulk": lambda s: tags.change_many(s, boss, shop.id, BulkTags(keys=["TC-1"], add=["new"])),
        "rename": lambda s: tags.rename_tag(s, boss, shop.id, smoke, "new"),
        "delete": lambda s: tags.delete_tag(s, boss, shop.id, smoke, remove_from_cases=True),
        "create": lambda s: tags.create_tag(s, boss, shop.id, "new"),
    }
    with pytest.raises(RuntimeError), shop.world.database.transaction() as session:
        work[what](session)
    assert (names(shop), numbers(shop, "TC-1")) == ({"smoke": 1}, (1, 1))


# Many at once: speed, and changes at the same moment


def test_changing_many_cases_takes_a_fixed_number_of_statements(shop: Shop) -> None:
    statements: list[str] = []

    def count(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement)

    taken: dict[str, set[int]] = {}
    event.listen(shop.world.database.engine, "before_cursor_execute", count)
    try:
        for size in (2, 60):
            keys = [shop.create()["key"] for _ in range(size)]

            def note(what: str) -> None:
                taken.setdefault(what, set()).add(len(statements))
                statements.clear()

            statements.clear()
            bulk(shop, keys, add=[f"n{size}"])
            note("add")
            path = f"/{tag_id(shop, f'n{size}')}"
            statements.clear()
            shop.tags("leo", "PATCH", path, {"name": "r"})
            note("rename")
            shop.tags("leo", "DELETE", f"{path}?remove_from_cases=true", status=204)
            note("delete")
            shop.tags("sam")
            note("list")
    finally:
        event.remove(shop.world.database.engine, "before_cursor_execute", count)
    assert {what: len(counts) for what, counts in taken.items()} == dict.fromkeys(taken, 1), taken
    assert max(max(counts) for counts in taken.values()) <= 15, taken


def principal(shop: Shop, name: str) -> UserPrincipal:
    with shop.world.database.transaction() as session:
        return UserPrincipal(session.query(User).filter_by(name=name.title()).one())


@pytest.mark.parametrize("kind", ["bulk", "rename", "remove"])
@pytest.mark.parametrize("meanwhile", ["archive", "edit", "delete", "rename"])
def test_a_change_at_any_moment_never_mixes_two_states(
    shop: Shop, kind: str, meanwhile: str
) -> None:
    """Bulk, rename and delete meet another change after each of their statements."""
    boss = principal(shop, "boss")

    def other(work: Callable[[Session], object]) -> Callable[[], None]:
        def run() -> None:
            # It either gets in between completely, or waits for the lock and gives up here.
            try:
                with shop.world.database.transaction() as session:
                    session.execute(text("SET LOCAL lock_timeout = '40ms'"))
                    work(session)
            except Exception as exc:
                if "lock timeout" not in str(exc) and not isinstance(exc, AppError):
                    raise

        return run

    others: dict[str, Callable[[Session], object]] = {
        "archive": lambda s: cases.archive_case(s, boss, shop.id, "AB-2"),
        "edit": lambda s: cases.update_case(
            s, boss, shop.id, "AB-2", CaseUpdate(revision=1, title="Edited", tags=["edited"])
        ),
        "delete": lambda s: cases.delete_case(s, boss, shop.id, "AB-2"),
        "rename": lambda s: tags.rename_tag(s, boss, shop.id, tag_id(shop, "other"), "renamed"),
    }
    works: dict[str, Callable[[], Any]] = {
        "bulk": lambda: shop.world.client.post(
            f"{shop.url}/bulk-tags",
            json={"keys": ["AB-1", "AB-2"], "add": ["new"]},
            headers=shop.headers["leo"],
        ),
        "rename": lambda: shop.world.client.patch(
            f"{shop.project_url}/tags/{smoke}", json={"name": "new"}, headers=shop.headers["leo"]
        ),
        "remove": lambda: shop.world.client.delete(
            f"{shop.project_url}/tags/{smoke}?remove_from_cases=true", headers=shop.headers["leo"]
        ),
    }
    number, happened = 0, True
    while happened:
        number += 1
        with shop.world.database.transaction() as session:
            session.execute(text("TRUNCATE test_cases, deleted_test_case_keys, tags CASCADE"))
        for key in ("AB-1", "AB-2"):
            shop.create(key=key, tags=["smoke", "other"])
        smoke = tag_id(shop, "smoke")
        with after_statement(number, other(others[meanwhile])) as was_changed:
            answer = works[kind]()
            happened = was_changed()
        assert answer.status_code < 500, (number, answer.text)
        check_links(shop)
    assert number > 5


def check_links(shop: Shop) -> None:
    """The log tells how each case got the tags that it has now."""
    with shop.world.database.transaction() as session:
        wrong = session.execute(
            text(
                "SELECT c.key_code FROM test_cases c CROSS JOIN LATERAL (SELECT changes_json AS j,"
                " action FROM audit_logs WHERE entity_type = 'test_case'"
                " AND entity_id = c.id::text AND changes_json ? 'tags' ORDER BY id DESC LIMIT 1) l"
                " WHERE CASE WHEN action = 'test_case.create' THEN j -> 'tags'"
                " ELSE j -> 'tags' -> 'to' END <> (SELECT coalesce(jsonb_agg(t.name ORDER BY"
                " t.name COLLATE \"C\"), '[]') FROM test_case_tags x JOIN tags t"
                " ON t.id = x.tag_id WHERE x.test_case_id = c.id)"
            )
        ).all()
        assert wrong == []
        # Each change that was logged counted once.
        assert (
            session.scalar(
                text(
                    "SELECT count(*) FROM test_cases c WHERE revision <> (SELECT count(*) FROM"
                    " audit_logs WHERE entity_type = 'test_case' AND entity_id = c.id::text)"
                )
            )
            == 0
        )


def test_everyone_changes_tags_at_once(shop: Shop) -> None:
    """Real transactions side by side: no deadlock, no error and nothing lost."""
    boss = principal(shop, "boss")
    count = 12
    for number in range(count):
        shop.create(key=f"AB-{number}", tags=["smoke", "a"])
    keys = [f"AB-{number}" for number in range(count)]
    barrier = threading.Barrier(8)

    def add(name: str, order: list[str]) -> Callable[[Session, int], object]:
        def change(session: Session, turn: int) -> object:
            data = BulkTags(keys=order, add=[f"{name}{turn}"], remove=[f"{name}{turn - 1}"])
            return tags.change_many(session, boss, shop.id, data)

        return change

    def edit(session: Session, turn: int) -> object:
        key = keys[turn % count]
        now = cases.get_case(session, boss, shop.id, key)
        change = CaseUpdate(revision=now.revision, priority="high", tags=[*now.tags[:5], "edit"])
        return cases.update_case(session, boss, shop.id, key, change)

    def details(session: Session, turn: int) -> object:
        key = keys[-1 - turn % count]
        now = cases.get_case(session, boss, shop.id, key)
        title = CaseUpdate(revision=now.revision, title=f"Title {turn}")
        return cases.update_case(session, boss, shop.id, key, title)

    def rename(session: Session, turn: int) -> object:
        tag = next(tag for tag in tags.list_tags(session, boss, shop.id) if "smoke" in tag.name)
        return tags.rename_tag(session, boss, shop.id, tag.id, f"smoke {turn}")

    def archive(session: Session, turn: int) -> object:
        change = cases.restore_case if turn % 2 else cases.archive_case
        return change(session, boss, shop.id, keys[turn // 2 % count])

    def make(session: Session, turn: int) -> object:
        made = CaseCreate(title="New", key=f"CD-{turn}", tags=["smoke", "x", f"own{turn}"])
        cases.create_case(session, boss, shop.id, made)
        if turn % 2:
            cases.delete_case(session, boss, shop.id, f"CD-{turn}")
        return None

    def drop(session: Session, turn: int) -> object:
        tag = next((t for t in tags.list_tags(session, boss, shop.id) if t.name == "edit"), None)
        if tag:
            tags.delete_tag(session, boss, shop.id, tag.id, remove_from_cases=True)
        return None

    def run(work: Callable[[Session, int], object]) -> int:
        barrier.wait(10)
        done = 0
        for turn in range(300):
            if done == 20:
                break
            try:
                with shop.world.database.transaction() as session:
                    session.execute(text("SET LOCAL lock_timeout = '10s'"))
                    work(session, turn)
                done += 1
            except AppError:
                pass  # Someone else was first, and it says so.
        return done

    works = [add("up", keys), add("down", keys[::-1]), edit, details, rename, archive, make, drop]
    with ThreadPoolExecutor(8) as pool:
        done = [future.result(120) for future in [pool.submit(run, work) for work in works]]
    assert all(done), done
    check_links(shop)


def while_open(shop: Shop, first: Callable[[Session], object], second: Callable[[], Any]) -> Any:
    """What `second` answers when it starts after `first` and before that is committed."""
    with ThreadPoolExecutor(1) as pool:
        with shop.world.database.transaction() as session:
            first(session)
            waiting = pool.submit(second)
            wait_until_blocked(shop)
        return waiting.result(10)


def edit_tags(shop: Shop, key: str, names_: list[str]) -> Any:
    return shop.call("mia", "PATCH", f"/{key}", {"revision": 1, "tags": names_})


@pytest.mark.parametrize("second", ["edit", "bulk", "create"])
def test_two_people_can_type_the_same_new_tag_at_once(shop: Shop, second: str) -> None:
    boss = principal(shop, "boss")
    for _ in range(2):
        shop.create()
    works: dict[str, Callable[[], Any]] = {
        "edit": lambda: edit_tags(shop, "TC-2", ["new"]),
        "bulk": lambda: bulk(shop, ["TC-2"], add=["new"]),
        "create": lambda: shop.create(tags=["new"]),
    }
    change = CaseUpdate(revision=1, tags=["new"])
    while_open(shop, lambda s: cases.update_case(s, boss, shop.id, "TC-1", change), works[second])
    assert names(shop) == {"new": 2}
    assert [row.action for row in shop.world.audit()].count("tag.create") == 1


def test_a_tag_made_in_the_manager_meanwhile_is_used(shop: Shop) -> None:
    boss = principal(shop, "boss")
    shop.create()
    while_open(
        shop,
        lambda s: tags.create_tag(s, boss, shop.id, "new"),
        lambda: edit_tags(shop, "TC-1", ["new"]),
    )
    assert names(shop) == {"new": 1}


@pytest.mark.parametrize("second", ["edit", "bulk"])
def test_a_tag_deleted_meanwhile_is_made_again_for_whoever_adds_it(shop: Shop, second: str) -> None:
    boss = principal(shop, "boss")
    shop.create(tags=["smoke"])
    shop.create()
    smoke = tag_id(shop, "smoke")
    works: dict[str, Callable[[], Any]] = {
        "edit": lambda: edit_tags(shop, "TC-2", ["smoke"]),
        "bulk": lambda: bulk(shop, ["TC-2"], add=["smoke"]),
    }
    while_open(
        shop,
        lambda s: tags.delete_tag(s, boss, shop.id, smoke, remove_from_cases=True),
        works[second],
    )
    assert (tags_of(shop, "TC-1"), tags_of(shop, "TC-2")) == ([], ["smoke"])
    assert tag_id(shop, "smoke") != smoke
    check_links(shop)


@pytest.mark.parametrize("second", ["edit", "bulk"])
def test_adding_a_tag_during_its_rename_uses_the_name_that_was_typed(
    shop: Shop, second: str
) -> None:
    """Otherwise the case gets another tag than the log and the answer say."""
    boss = principal(shop, "boss")
    shop.create(tags=["smoke"])
    shop.create()
    smoke = tag_id(shop, "smoke")
    works: dict[str, Callable[[], Any]] = {
        "edit": lambda: edit_tags(shop, "TC-2", ["smoke"]),
        "bulk": lambda: bulk(shop, ["TC-2"], add=["smoke"]),
    }
    while_open(shop, lambda s: tags.rename_tag(s, boss, shop.id, smoke, "fast"), works[second])
    assert (tags_of(shop, "TC-1"), tags_of(shop, "TC-2")) == (["fast"], ["smoke"])
    check_links(shop)


@pytest.mark.parametrize("second", ["rename", "delete"])
def test_a_rename_or_delete_reaches_a_case_that_just_got_the_tag(shop: Shop, second: str) -> None:
    boss = principal(shop, "boss")
    shop.create(tags=["smoke"])
    shop.create()
    path = f"/{tag_id(shop, 'smoke')}"
    change = CaseUpdate(revision=1, tags=["smoke"])
    works: dict[str, Callable[[], Any]] = {
        "rename": lambda: shop.tags("leo", "PATCH", path, {"name": "fast"}),
        "delete": lambda: shop.tags("leo", "DELETE", f"{path}?remove_from_cases=true", status=204),
    }
    answer = while_open(
        shop, lambda s: cases.update_case(s, boss, shop.id, "TC-2", change), works[second]
    )
    if second == "rename":
        assert answer["case_count"] == 2
    assert tags_of(shop, "TC-2") == (["fast"] if second == "rename" else [])
    assert numbers(shop, "TC-2") == (3, 1)
    check_links(shop)


def lose_the_right(shop: Shop, session: Session, how: str, name: str, token_id: int) -> None:
    boss = principal(shop, "boss")
    user = principal(shop, name).user.id
    if how == "removed":
        projects.remove_member(session, boss, shop.id, user)
    elif how == "viewer":
        projects.change_member_role(session, boss, shop.id, user, Role.VIEWER)
    else:
        projects.revoke_token(session, boss, shop.id, token_id)


WAITS = {
    "project": (
        *("create tag", "rename tag", "delete tag", "bulk", "create case", "edit tags"),
        "delete case",
    ),
    "case": ("edit title", "archive", "restore"),
}
LOSSES = {"removed": 404, "viewer": 403, "revoked": 401}


@pytest.mark.parametrize(
    ("lock", "what", "how"),
    [
        *((lock, what, how) for lock, all_ in WAITS.items() for what in all_ for how in LOSSES),
        # These hold the project already, so meanwhile no member can lose a role, but a token
        # can be revoked. Deleting a tag is not for tokens.
        *(("case", what, "revoked") for what in ("rename tag", "bulk", "edit tags")),
    ],
)
def test_nobody_changes_anything_after_losing_the_right_while_waiting(
    shop: Shop, lock: str, what: str, how: str
) -> None:
    """The request was allowed when it came, and then had to wait for a lock."""
    boss = principal(shop, "boss")
    shop.create(tags=["smoke"])
    shop.create()
    shop.call("mia", "POST", "/TC-2/archive")
    url, headers = shop.url, shop.headers
    smoke = f"{shop.project_url}/tags/{tag_id(shop, 'smoke')}"
    token_id, raw = make_token(shop.world, shop.id, "ci", role="qa_lead", kind="ci")
    requests: dict[str, tuple[str, str, object]] = {
        "create tag": ("POST", f"{shop.project_url}/tags", {"name": "new"}),
        "rename tag": ("PATCH", smoke, {"name": "new"}),
        "delete tag": ("DELETE", f"{smoke}?remove_from_cases=true", None),
        "bulk": ("POST", f"{url}/bulk-tags", {"keys": ["TC-1"], "add": ["new"]}),
        "create case": ("POST", url, {"title": "New"}),
        "edit tags": ("PATCH", f"{url}/TC-1", {"revision": 1, "tags": ["new"]}),
        "delete case": ("DELETE", f"{url}/TC-1", None),
        "edit title": ("PATCH", f"{url}/TC-1", {"revision": 1, "title": "New"}),
        "archive": ("POST", f"{url}/TC-1/archive", None),
        "restore": ("POST", f"{url}/TC-2/restore", None),
    }
    method, path, body = requests[what]
    who = {"Authorization": f"Bearer {raw}"} if how == "revoked" else headers["leo"]
    before = len(shop.world.audit())

    def first(session: Session) -> None:
        # Changes nothing, but holds the lock that the request needs.
        if what == "restore":
            cases.archive_case(session, boss, shop.id, "TC-2")
        elif lock == "case":
            cases.restore_case(session, boss, shop.id, "TC-1")
        else:
            lock_project(session, boss, shop.id, Role.VIEWER)
        lose_the_right(shop, session, how, "leo", token_id)

    answer = while_open(
        shop, first, lambda: shop.world.client.request(method, path, json=body, headers=who)
    )
    assert answer.status_code == LOSSES[how], answer.text
    assert len(shop.world.audit()) == before + 1  # Only that the right was taken away.
    assert (names(shop), tags_of(shop, "TC-1")) == ({"smoke": 1}, ["smoke"])


def test_the_log_tells_which_tags_a_deleted_case_had(shop: Shop) -> None:
    shop.create(tags=["smoke", "cart"])
    shop.create()
    for key in ("TC-1", "TC-2"):
        shop.call("leo", "DELETE", f"/{key}", status=204)
    rows = [row.changes_json for row in shop.world.audit() if row.action == "test_case.delete"]
    assert rows == [
        {"key": "TC-1", "title": "Pay", "tags": ["cart", "smoke"]},
        {"key": "TC-2", "title": "Pay"},
    ]


def test_bulk_waits_for_an_edit_and_keeps_its_tags(shop: Shop) -> None:
    boss = principal(shop, "boss")
    shop.create(tags=["old"])
    with ThreadPoolExecutor(1) as pool:
        with shop.world.database.transaction() as session:
            change = CaseUpdate(revision=1, title="Edited", tags=["edited"])
            cases.update_case(session, boss, shop.id, "TC-1", change)
            waiting = pool.submit(bulk, shop, ["TC-1"], add=["bulk"])
            wait_until_blocked(shop)
        assert waiting.result(10) == {"changed": 1, "unchanged": 0}
    assert tags_of(shop, "TC-1") == ["bulk", "edited"]
    assert numbers(shop, "TC-1") == (3, 2)


def test_bulk_waits_for_an_archive_and_then_refuses(shop: Shop) -> None:
    boss = principal(shop, "boss")
    for _ in range(2):
        shop.create(tags=["old"])
    with ThreadPoolExecutor(1) as pool:
        with shop.world.database.transaction() as session:
            cases.archive_case(session, boss, shop.id, "TC-2")
            waiting = pool.submit(bulk, shop, ["TC-1", "TC-2"], 409, add=["new"])
            wait_until_blocked(shop)
        assert "TC-2" in waiting.result(10)["error"]["message"]
    assert (tags_of(shop, "TC-1"), tags_of(shop, "TC-2")) == (["old"], ["old"])
