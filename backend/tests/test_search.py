"""Slice S03: finding cases by key, words, mistyped titles, tags and other fields."""

import json
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from typing import Any
from urllib.parse import quote, urlencode

import pytest
from sqlalchemy import event, text

from tests.conftest import Shop, after_statement
from tests.many_cases import add_many_cases
from tms.access import Role, UserPrincipal
from tms.core.words import plain_words
from tms.features.accounts.models import User
from tms.features.cases import service
from tms.features.cases.schemas import CaseUpdate


def search(shop: Shop, **params: object) -> Any:
    return shop.call("sam", "GET", f"/search?{urlencode(params, doseq=True)}")


def refused(shop: Shop, params: dict[str, object]) -> Any:
    query = urlencode(params, doseq=True)
    return shop.error("sam", "GET", f"/search?{query}", None, 422)


def found(shop: Shop, **params: object) -> list[str]:
    answer = search(shop, **params)
    keys = [item["key"] for item in answer["items"]]
    if answer["next_cursor"] is None and "cursor" not in params:
        assert answer["total"] == len(keys)
    return keys


def step(action: str, data: str = "", expected: str = "") -> dict[str, str]:
    return {"action": action, "data": data, "expected": expected}


# AC1


def test_the_exact_key_comes_first_then_keys_that_start_with_it(shop: Shop) -> None:
    shop.create(title="Log in", key="TC-1")
    shop.create(title="Mentions it", key="AB-1", steps=[step("Do TC-1 first")])
    shop.create(title="Mentions TC-1 in the title", key="AB-2")
    for number in (10, 100, 11):
        shop.create(title="Other", key=f"TC-{number}")
    for q in ("tc-1", " TC-1 "):
        assert found(shop, q=q) == ["TC-1", "TC-11", "TC-10", "TC-100", "AB-2", "AB-1"]
    assert found(shop, q="TC-10")[:2] == ["TC-10", "TC-100"]
    assert found(shop, q="ab") == ["AB-2", "AB-1"]


# AC2


def test_all_words_have_to_match_and_the_title_counts_more(shop: Shop) -> None:
    shop.create(title="Check out", preconditions="A saved address.", steps=[step("Use a card")])
    shop.create(title="Pay with a saved card")
    shop.create(title="Saved searches", steps=[step("Go", data="Visa CARD", expected="Paid")])
    shop.create(title="Only a card is mentioned here", steps=[step("Nothing else")])
    assert found(shop, q="saved card") == ["TC-2", "TC-3", "TC-1"]
    assert found(shop, q="saved ca") == ["TC-2", "TC-3", "TC-1"]
    assert found(shop, q="Card, SAVED!") == ["TC-2", "TC-3", "TC-1"]
    assert found(shop, q="visa paid") == ["TC-3"]
    # Only the last word may be unfinished, and there is no stemming.
    assert "TC-1" not in found(shop, q="sav address")
    assert "TC-3" not in found(shop, q="cards visa")
    # The mention of both words in the title does not need them side by side.
    assert found(shop, q="mentioned card") == ["TC-4"]


def test_the_title_counts_more_even_when_the_words_are_closer_elsewhere(shop: Shop) -> None:
    """The score alone would turn these round."""
    shop.create(title=f"Saved {'and another thing ' * 9}card")
    shop.create(title="Other", steps=[step("saved card")])
    assert found(shop, q="saved card") == ["TC-1", "TC-2"]


@pytest.mark.parametrize("q", ["add/remove", "remove", "script", "alert", "example", "v2.1", "2.1"])
def test_words_next_to_punctuation_are_found(shop: Shop, q: str) -> None:
    text_ = "Click add/remove, type <script>alert(1)</script> and me@example.com in v2.1"
    shop.create(title="Punctuation", steps=[step(text_)])
    expected = [] if q == "2.1" else ["TC-1"]  # "v2" is a word of its own.
    assert found(shop, q=q) == expected


# AC3


def test_a_mistyped_title_is_found_after_the_words(shop: Shop) -> None:
    shop.create(title="Pay with a saved card")
    shop.create(title="Restablecer la contraseña")
    shop.create(title="Go through the checkout with the keyboard only")
    shop.create(title="Sign in with a wrong password")
    for q in ("pay wiht a savd card", "PAY WITH SAVDE CARD", "savd card"):
        assert found(shop, q=q) == ["TC-1"]
    for q in ("contrasena", "CONTRASEÑA", "contrasen\u0303a", "contrase"):
        assert found(shop, q=q) == ["TC-2"]
    assert found(shop, q="chekout") == ["TC-3"]
    assert found(shop, q="passwrod") == ["TC-4"]
    assert found(shop, q="zebra") == []
    # Exact words first, a similar title after them.
    shop.create(title="Pay with a savd card")
    assert found(shop, q="pay with a saved card") == ["TC-1", "TC-5"]


def test_search_follows_a_change_of_the_text(shop: Shop) -> None:
    shop.create(title="Old title", steps=[step("Old step")])
    change = {"revision": 1, "title": "Fresh title", "steps": [step("Fresh step")]}
    shop.call("mia", "PATCH", "/TC-1", change)
    assert (found(shop, q="old"), found(shop, q="fresh step")) == ([], ["TC-1"])
    shop.call("mia", "PATCH", "/TC-1", {"revision": 2, "preconditions": "Éclair"})
    assert (found(shop, q="eclair"), found(shop, q="fresh step")) == (["TC-1"], ["TC-1"])


@pytest.mark.parametrize(
    "q",
    [
        *["%", "_", "\\", "&", "|", "!", ":", "*", "(", ")", "'", '"', "<->", ":*", "''", "\\'"],
        *["%%%", "a & b", "a | b", "!pay", "pay:*", "pay:A", "'pay", "pay\\", "(pay", "pay'"],
        *["a <-> b", "pay & !card", "TC-%", "T_-1", "\u200b", "🙂", "\ud7ff", "ß", "1e5", "0x1f"],
        *["-", "TC-", "--1", "' OR 1=1 --", "x" * 200, "é" * 200, "ﷺ" * 200, "\t\n", "  "],
    ],
)
def test_nothing_typed_is_an_operator_or_breaks_the_search(shop: Shop, q: str) -> None:
    shop.create(title="Pay with a card")
    keys = found(shop, q=q)
    words = plain_words(q)
    if not q.strip() or words in ("pay", "tc"):
        assert keys == ["TC-1"]
    elif not words:
        assert keys == []


def test_letters_that_take_most_room_can_be_saved_and_found(shop: Shop) -> None:
    """The longest text that a case can hold in the tests' 64 KB, and beyond the limit."""
    steps = [step("ﷺ" * 1900) for _ in range(8)]  # Each becomes 18 letters.
    shop.create(title="ﷺ" * 200, steps=[*steps, step("needle")])
    assert found(shop, q="ﷺ") == ["TC-1"]
    with shop.world.database.transaction() as session:
        length = session.scalar(text("SELECT length(search_body) FROM test_cases"))
    assert length == service.MAX_SEARCH_BODY
    # Different short words are the worst for a tsvector.
    body = " ".join(chr(0x20000 + number) for number in range(50_000))
    assert len(body) < service.MAX_SEARCH_BODY
    with shop.world.database.transaction() as session:
        session.execute(text("UPDATE test_cases SET search_body = :body"), {"body": body})


# AC4


@pytest.fixture
def tagged(shop: Shop) -> Shop:
    shop.create(title="One", tags=["smoke", "payments"])
    shop.create(title="Two", tags=["smoke"])
    shop.create(title="Three", tags=["payments"])
    shop.create(title="Four")
    return shop


def test_all_tags_or_any_of_them(tagged: Shop) -> None:
    both = ["smoke", "payments"]
    assert found(tagged, tags=both) == found(tagged, tags=both, tag_match="all") == ["TC-1"]
    assert found(tagged, tags=both, tag_match="any") == ["TC-3", "TC-2", "TC-1"]
    assert found(tagged, tags=[" SMOKE ", "smoke", "Payments"]) == ["TC-1"]
    # A tag that does not exist, or cannot exist, is not an error.
    for unknown in ("nope", "a,b", "x" * 60, ""):
        assert found(tagged, tags=["smoke", unknown]) == []
        assert found(tagged, tags=["smoke", unknown], tag_match="any") == ["TC-2", "TC-1"]
    first = search(tagged, tags=both)["items"][0]
    assert first["tags"] == ["payments", "smoke"]
    assert "steps" not in first


# AC5


def test_filters_narrow_each_other_and_values_of_one_widen_it(shop: Shop) -> None:
    shop.create(title="Pay one", tags=["smoke"], priority="high", status="active")
    shop.create(title="Pay two", tags=["smoke"], priority="low", kind="automated")
    shop.create(title="Pay three", priority="high", kind="automated")
    shop.create(title="Other", tags=["smoke"], priority="high")
    shop.create(title="Pay four", tags=["smoke"], priority="critical")
    shop.call("mia", "POST", "/TC-5/archive")
    assert found(shop, priority=["high", "low"]) == ["TC-4", "TC-3", "TC-2", "TC-1"]
    assert found(shop, kind="automated") == ["TC-3", "TC-2"]
    assert found(shop, kind=["automated", "manual"], status="active") == ["TC-1"]
    assert found(shop, q="pay", tags="smoke", priority=["high", "low"], sort="newest") == [
        "TC-2",
        "TC-1",
    ]
    assert found(shop, q="pay", tags="smoke", priority="high", kind="manual", status="draft") == []
    assert found(shop, q="pay", archived="true") == ["TC-5"]


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"priority": "urgent"}, "priority.0"),
        ({"kind": ["manual", "robot"]}, "kind.1"),
        ({"status": ""}, "status.0"),
        ({"tag_match": "none"}, "tag_match"),
        ({"sort": "random"}, "sort"),
        ({"sort": "relevance"}, "sort"),
        ({"sort": "relevance", "q": "  "}, "sort"),
        ({"q": "x" * 201}, "q"),
        ({"q": "a\x00b"}, "q"),
        ({"limit": 0}, "limit"),
        ({"limit": 101}, "limit"),
        ({"cursor": "nonsense"}, "cursor"),
        ({"cursor": ""}, "cursor"),
        ({"tag": "smoke"}, "tag"),
    ],
)
def test_what_a_search_cannot_use_is_refused(
    shop: Shop, params: dict[str, object], field: str
) -> None:
    error = refused(shop, params)
    assert error["code"] == "validation_error"
    assert [detail["field"] for detail in error["details"]] == [field]
    assert refused(shop, {"tags": "a\x00b"})["code"] == "validation_error"


def test_the_word_search_is_not_a_key(shop: Shop) -> None:
    assert search(shop) == {"items": [], "total": 0, "next_cursor": None}
    assert shop.call("sam", "GET", "/search")["total"] == 0


# AC6


def many(shop: Shop, count: int = 2000) -> None:
    with shop.world.database.transaction() as session:
        add_many_cases(session, shop.id, count)
        session.execute(text("ANALYZE"))


def read_all(shop: Shop, limit: int = 50, **params: object) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = search(shop, limit=limit, **params)
    total = page["total"]
    while True:
        items += page["items"]
        if page["next_cursor"] is None:
            assert len(items) == total
            return items
        assert len(page["items"]) == limit
        page = search(shop, limit=limit, cursor=page["next_cursor"], **params)
        assert page["total"] == total


ORDERS: dict[str, Any] = {
    "newest": lambda case: -int(case["key"][3:]),
    "updated": lambda case: (-time.mktime(_when(case)), -int(case["key"][3:])),
    "title": lambda case: (plain_words(case["title"]), -int(case["key"][3:])),
    "priority": lambda case: (
        -["low", "medium", "high", "critical"].index(case["priority"]),
        -int(case["key"][3:]),
    ),
}


def _when(case: dict[str, Any]) -> time.struct_time:
    return time.strptime(case["updated_at"][:19], "%Y-%m-%dT%H:%M:%S")


def test_every_order_is_read_completely_with_and_without_words(shop: Shop) -> None:
    """The priorities and days repeat a lot, and so do the scores."""
    many(shop, 600)
    everything = {f"TC-{number}" for number in range(1, 601)}
    for sort, order in ORDERS.items():
        items = read_all(shop, sort=sort)
        assert {item["key"] for item in items} == everything
        assert items == sorted(items, key=order), sort
    best = read_all(shop, q="order")
    assert len(best) > 100
    assert read_all(shop, q="order", sort="relevance") == best
    assert [item["key"] for item in best] == found(shop, q="order", limit=100) + [
        item["key"] for item in best[100:]
    ]
    for sort, order in ORDERS.items():
        items = read_all(shop, limit=7 if sort == "title" else 50, q="order", sort=sort)
        assert {item["key"] for item in items} == {item["key"] for item in best}
        assert items == sorted(items, key=order), sort


def test_cases_with_the_same_score_come_newest_first_and_only_once(shop: Shop) -> None:
    for _ in range(9):
        shop.create(title="Pay with a card")
    keys = [item["key"] for item in read_all(shop, limit=2, q="card pay")]
    assert keys == [f"TC-{number}" for number in range(9, 0, -1)]


def test_paging_goes_on_while_other_cases_change(shop: Shop) -> None:
    for number in range(8):
        shop.create(title=f"Pay {number}")
    for sort in ("newest", "updated", "title", "priority", "relevance"):
        first = search(shop, q="pay", sort=sort, limit=3)
        seen = [item["key"] for item in first["items"]]
        # One that was shown goes, and a new one comes.
        shop.call("mia", "POST", f"/{seen[1]}/archive")
        new = shop.create(title="Pay 0 more")["key"]
        rest = search(shop, q="pay", sort=sort, limit=100, cursor=first["next_cursor"])
        seen += [item["key"] for item in rest["items"] if item["key"] != new]
        assert sorted(seen) == [f"TC-{number}" for number in range(1, 9)], sort
        for key in (seen[1], new):
            # As it was, for the next order.
            if key == new:
                shop.call("leo", "DELETE", f"/{key}", status=204)
            else:
                shop.call("mia", "POST", f"/{key}/restore")


def test_a_cursor_only_fits_its_own_filters(shop: Shop) -> None:
    for number in range(3):
        shop.create(title=f"Pay {number}", tags=["smoke", "old"])
    given: dict[str, object] = {"q": "pay", "tags": ["smoke", "old"], "limit": 1}
    cursor = search(shop, **given)["next_cursor"]
    for other in (
        {"q": "pa"},
        {"q": ""},
        {"tags": ["smoke"]},
        {"tag_match": "any"},
        {"priority": "medium"},
        {"kind": "manual"},
        {"status": "draft"},
        {"archived": "true"},
        {"sort": "newest"},
    ):
        error = refused(shop, given | other | {"cursor": cursor})
        assert error["details"][0]["field"] == "cursor", other
    # The same filters written differently, and another page size.
    same: dict[str, object] = {
        "q": " pay ",
        "tags": ["Old", "smoke", "old"],
        "sort": "relevance",
        "limit": 2,
    }
    assert len(search(shop, cursor=cursor, **same)["items"]) == 2
    other_project = shop.world.project("other", sam=Role.VIEWER)
    url = f"/api/v1/projects/{other_project}/test-cases/search?{urlencode(given, doseq=True)}"
    answer = shop.world.client.get(f"{url}&cursor={cursor}", headers=shop.headers["sam"])
    assert answer.status_code == 422


@pytest.mark.parametrize("sort", ["relevance", "newest", "updated", "title", "priority"])
def test_a_forged_cursor_is_refused_or_harmless(shop: Shop, sort: str) -> None:
    shop.create()
    shop.create()
    cursor = search(shop, q="pay", sort=sort, limit=1)["next_cursor"]
    real = json.loads(urlsafe_b64decode(cursor + "=="))
    bad: list[Any] = [None, "x", "\ud800", "\x00", 10**30, float("inf"), float("nan"), [], {}, 0.5]
    forged = [[], {}, 7, None, real[:-1], [*real, 1], "[" * 5000, "x"]
    forged += [[*real[:at], value, *real[at + 1 :]] for value in bad for at in range(1, len(real))]
    for value in forged:
        raw = value if isinstance(value, str) else json.dumps(value)
        path = f"q=pay&sort={sort}&cursor={quote(urlsafe_b64encode(raw.encode()).decode())}"
        response = shop.world.client.get(f"{shop.url}/search?{path}", headers=shop.headers["sam"])
        assert response.status_code in (200, 422), (raw[:80], response.text)


# AC7


def test_the_default_order_depends_on_whether_there_are_words(shop: Shop) -> None:
    shop.create(title="beta card", priority="critical")
    shop.create(title="Älpha", steps=[step("card")])
    shop.create(title="alpha two card card", priority="low")
    assert found(shop) == found(shop, sort="newest") == ["TC-3", "TC-2", "TC-1"]
    # The one with the word in the steps comes last, though it is not the oldest.
    assert found(shop, q="card")[-1] == "TC-2"
    assert found(shop, q="card") == found(shop, q="card", sort="relevance")
    assert found(shop, q="card", sort="newest") == ["TC-3", "TC-2", "TC-1"]
    assert found(shop, sort="title") == ["TC-2", "TC-3", "TC-1"]
    assert found(shop, sort="priority") == ["TC-1", "TC-2", "TC-3"]
    shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "kind": "automated"})
    assert found(shop, sort="updated") == ["TC-1", "TC-3", "TC-2"]


# AC8


def plan_of(shop: Shop, **params: object) -> str:
    """The plan PostgreSQL really chooses for a search, with nothing forced."""
    seen: list[tuple[str, Any]] = []

    def note(_c: object, _cur: object, statement: str, parameters: Any, *_: object) -> None:
        if "WITH matches" in statement:
            seen.append((statement, parameters))

    event.listen(shop.world.database.engine, "before_cursor_execute", note)
    try:
        search(shop, **params)
    finally:
        event.remove(shop.world.database.engine, "before_cursor_execute", note)
    with shop.world.database.transaction() as session:
        # What the search itself sets, because the operator reads it.
        session.execute(text("SET LOCAL pg_trgm.word_similarity_threshold = 0.5"))
        connection = session.connection()
        rows = connection.exec_driver_sql(f"EXPLAIN {seen[0][0]}", seen[0][1]).all()
    return "\n".join(row[0] for row in rows)


def test_searches_use_the_new_indexes_and_are_fast(shop: Shop) -> None:
    """PostgreSQL uses an index when it saves work, so for words that are in few of the cases.

    With 2,000 cases it reads the whole table from about 5 to 7% of them on, which is quicker
    then. Those searches are only held to the time limit.
    """
    many(shop)
    searches: list[tuple[dict[str, object], str]] = [
        ({"q": "expired warranty"}, "ix_test_cases_search_vector"),
        ({"q": "insurence"}, "ix_test_cases_search_title"),
        ({"q": "TC-157"}, "ix_test_cases_key_code"),
        ({"tags": ["smoke"]}, "ix_test_case_tags_tag_id_test_case_id"),
    ]
    for params, index in searches:
        assert search(shop, **params)["total"] > 0, params
        plan = plan_of(shop, **params)
        assert index in plan, f"{params}\n{plan}"
        # The cases that match are never found by reading the whole table.
        assert "Seq Scan on test_cases test_cases_1" not in plan, f"{params}\n{plan}"
    broad: list[dict[str, object]] = [
        {"q": "a"},
        {"q": "the order"},
        {"q": "cart"},
        {},
    ]
    broad.append({"tags": ["smoke", "area 0"]})
    for params in [*(params for params, _ in searches), *broad]:
        search(shop, **params)
        started = time.perf_counter()
        search(shop, **params)
        assert time.perf_counter() - started < 0.3, params


# What belongs together, and isolation


def test_a_page_is_of_one_moment_whenever_a_change_gets_in_between(shop: Shop) -> None:
    with shop.world.database.transaction() as session:
        boss = UserPrincipal(session.query(User).filter_by(name="Boss").one())

    def change() -> None:
        with shop.world.database.transaction() as session:
            session.execute(text("SET LOCAL lock_timeout = '2s'"))
            both = CaseUpdate(revision=1, title="Pay new", tags=["new"])
            service.update_case(session, boss, shop.id, "TC-1", both)
            service.archive_case(session, boss, shop.id, "TC-2")

    for path in ("/search?q=pay", ""):
        number, happened, answers = 0, True, set()
        while happened:
            number += 1
            with shop.world.database.transaction() as session:
                session.execute(text("TRUNCATE test_cases, deleted_test_case_keys, tags CASCADE"))
                session.execute(text("UPDATE projects SET last_case_number = 0"))
            shop.create(title="Pay old", tags=["old"])
            shop.create(title="Pay two", tags=["old"])
            with after_statement(number, change) as was_changed:
                answer = shop.call("sam", "GET", path)
                happened = was_changed()
            assert answer["total"] == len(answer["items"])
            answers.add(str([(item["title"], item["tags"]) for item in answer["items"]]))
        before, after = [("Pay two", ["old"]), ("Pay old", ["old"])], [("Pay new", ["new"])]
        assert answers == {str(before), str(after)}


def test_search_never_shows_another_project(shop: Shop) -> None:
    shop.create(title="Ours", tags=["smoke"])
    other = shop.world.project("other", eve=Role.ADMIN)
    eve = shop.world.login("eve")
    url = f"/api/v1/projects/{other}"
    made = shop.world.client.post(
        f"{url}/test-cases", json={"title": "Theirs", "tags": ["smoke"]}, headers=eve
    )
    assert made.json()["key"] == "TC-1"
    for query in ("", "?q=tc-1", "?q=theirs", "?q=ours", "?tags=smoke", "?q=thiers"):
        ours = shop.call("sam", "GET", f"/search{query}")["items"]
        theirs = shop.world.client.get(f"{url}/test-cases/search{query}", headers=eve).json()
        assert {item["title"] for item in ours} <= {"Ours"}
        assert {item["title"] for item in theirs["items"]} <= {"Theirs"}
        outside = shop.world.client.get(f"{shop.url}/search{query}", headers=eve)
        assert outside.json()["error"]["message"] == "Project not found."


def test_a_search_takes_the_same_number_of_queries_at_any_length(shop: Shop) -> None:
    statements: list[str] = []

    def count(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement)

    many(shop, 200)
    event.listen(shop.world.database.engine, "before_cursor_execute", count)
    try:
        numbers = set()
        for limit in (1, 100):
            statements.clear()
            assert len(search(shop, q="order", limit=limit)["items"]) >= limit // 5
            numbers.add(len(statements))
    finally:
        event.remove(shop.world.database.engine, "before_cursor_execute", count)
    assert len(numbers) == 1
    assert max(numbers) <= 6
