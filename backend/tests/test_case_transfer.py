"""Import and export (S06). The numbers are those of the acceptance criteria."""

import csv
import json
import random
import re
import time
import tracemalloc
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from sqlalchemy import event, func, select, text
from starlette.datastructures import Headers

from tests import qase_file
from tests.conftest import Shop, World, after_statement, make_settings, wait_until_blocked
from tests.many_cases import add_many_cases
from tests.test_mcp import make_token
from tms import sample_data
from tms.access import Role
from tms.core import audit
from tms.core.audit import AuditLog
from tms.core.db import Base
from tms.core.errors import Invalid
from tms.features.accounts.schemas import UserCreate
from tms.features.case_transfer import layouts, reading
from tms.features.case_transfer.models import ImportJob
from tms.features.case_transfer.reading import FileContent
from tms.features.case_transfer.routes import who_may_import
from tms.features.case_transfer.schemas import ImportFile
from tms.features.case_transfer.service import _as_csv, _OpenFile
from tms.features.cases.models import TestCase as CaseRow
from tms.features.cases.models import TestCaseVersion as VersionRow
from tms.features.tags.schemas import TagName
from tms.main import create_app

FILES = Path(__file__).parent / "files"
HEADER = "key,title,preconditions,priority,kind,status,tags,step,action,data,expected\n"


def read(name: str) -> str:
    return (FILES / name).read_text(encoding="utf-8")


def file_of(content: str, mapping: object = None, name: str = "cases.csv") -> dict[str, Any]:
    kind = "json" if name.endswith("json") else "csv"
    body: dict[str, Any] = {"file_name": name, "format": kind, "content": content}
    return body if mapping is None else body | {"mapping": mapping}


def preview(
    shop: Shop, content: str, mapping: object = None, name: str = "cases.csv", status: int = 200
) -> Any:
    return shop.call(
        "leo", "POST", "/import/preview", file_of(content, mapping, name), status=status
    )


def send(shop: Shop, body: object, key: str | None = None, name: str = "leo") -> Any:
    headers = shop.headers[name] | ({"Idempotency-Key": key} if key else {})
    return shop.world.client.post(f"{shop.url}/import", json=body, headers=headers)


def body_of(shown: Any, content: str, name: str = "cases.csv", **more: object) -> dict[str, Any]:
    mapping = None if name.endswith("json") else shown["mapping"]
    return file_of(content, mapping, name) | {"preview_hash": shown["preview_hash"]} | more


def apply(
    shop: Shop, content: str, mapping: object = None, name: str = "cases.csv", **more: object
) -> Any:
    """Preview and import. Both have to say the same."""
    shown = preview(shop, content, mapping, name)
    answer = send(shop, body_of(shown, content, name, **more), str(uuid4()))
    assert answer.status_code == 200, answer.text
    done = answer.json()
    counts = shown["counts"]
    assert [done[name] for name in ("created", "updated", "unchanged", "errors")] == [
        counts[name] for name in ("new", "changed", "unchanged", "error")
    ]
    return done


def outcomes(shown: Any) -> list[tuple[str | None, str]]:
    return [(case["key"], case["outcome"]) for case in shown["cases"]]


def messages(shown: Any) -> list[tuple[int, str]]:
    return [(error["row"], error["message"]) for case in shown["cases"] for error in case["errors"]]


def rows_of_tables(world: World) -> dict[str, int]:
    with world.database.transaction() as session:
        return {
            table.name: session.scalar(select(func.count()).select_from(table)) or 0
            for table in Base.metadata.sorted_tables
        }


def export(shop: Shop, query: str = "format=csv", name: str = "sam") -> str:
    answer = shop.world.client.get(f"{shop.url}/export?{query}", headers=shop.headers[name])
    assert answer.status_code == 200, answer.text
    return answer.content.decode()


def rows_of(content: str) -> list[dict[str, str]]:
    return list(csv.DictReader(StringIO(content.removeprefix("\ufeff"), newline="")))


def step(action: str, expected: str = "", data: str = "") -> dict[str, str]:
    return {"action": action, "data": data, "expected": expected}


# AC1


def test_ac1_the_preview_counts_and_lists_every_case_and_writes_nothing(shop: Shop) -> None:
    for number in range(1, 19):
        shop.create(key=f"SHOP-{number}", title=f"Case {number}")
    lines = ["key,title,priority"]
    lines += [f"SHOP-{n},Case {n}{' again' if n <= 15 else ''},medium" for n in range(1, 19)]
    lines += [f"NEW-{n},New {n},high" for n in range(1, 101)]
    lines += ["bad key,Wrong key,low", f"SHOP-900,{'x' * 201},low"]
    before = rows_of_tables(shop.world)
    shown = preview(shop, "\n".join(lines))
    assert shown["counts"] == {"new": 100, "changed": 15, "unchanged": 3, "error": 2}
    assert len(shown["cases"]) == 120
    assert shown["cases"][0] == {
        "row": 2,
        "key": "SHOP-1",
        "title": "Case 1 again",
        "steps": 0,
        "outcome": "changed",
        "changes": ["title"],
        "notes": [],
        "errors": [],
    }
    assert [case["row"] for case in shown["cases"]] == list(range(2, 122))
    key_error, title_error = messages(shown)
    assert key_error[0] == 120 and key_error[1].startswith("Key: Use letters, numbers and hyphens.")
    assert title_error == (121, "Title: At most 200 characters are possible.")
    assert rows_of_tables(shop.world) == before


# AC2 and AC3


def test_ac2_columns_are_suggested_and_the_choice_of_the_user_counts(shop: Shop) -> None:
    content = "Test Case Key,Summary,Other name,Weight\nSHOP-1,Pay,Bezahlen,High\n"
    shown = preview(shop, content)
    assert shown["mapping"]["columns"] == {"Test Case Key": "key", "Summary": "title"}
    assert shown["columns"][1] == {"name": "Summary", "samples": ["Pay"]}
    chosen = {"columns": {"Test Case Key": "key", "Other name": "title", "Weight": "priority"}}
    shown = preview(shop, content, chosen)
    assert shown["cases"][0]["title"] == "Bezahlen"
    apply(shop, content, chosen)
    assert shop.call("sam", "GET", "/SHOP-1")["priority"] == "high"


def test_ac2_without_a_title_there_is_nothing_to_go_on_with(shop: Shop) -> None:
    content = "A,B\n1,Pay\n"
    first = preview(shop, content)
    assert (first["needs_title"], first["cases"]) == (True, [])
    assert [column["name"] for column in first["columns"]] == ["A", "B"]
    error = preview(shop, content, {"columns": {"A": "tag"}}, status=422)["error"]
    assert (error["code"], error["message"]) == (
        "validation_error",
        "Choose the column with the title.",
    )
    refused = send(shop, file_of(content, {"columns": {}}) | {"preview_hash": "x"}, "k")
    assert refused.status_code == 422


@pytest.mark.parametrize(
    ("mapping", "message"),
    [
        ({"columns": {"Nope": "title"}}, "no column Nope"),
        ({"columns": {"A": "title", "B": "title"}}, "Only one column"),
        ({"columns": {"A": "title", "B": "expected"}}, "action of a step"),
        ({"columns": {"A": "title", "B": "suite"}}, "Qase"),
        ({"columns": {"A": "title"}, "key_prefix": "SHOP"}, "prefix"),
        ({"columns": {"A": "title"}, "key_prefix": "1-"}, "prefix"),
    ],
)
def test_a_mapping_that_makes_no_sense_is_refused(
    shop: Shop, mapping: object, message: str
) -> None:
    assert message in preview(shop, "A,B\nx,y\n", mapping, status=422)["error"]["message"]


def test_ac3_a_value_the_tms_does_not_know_needs_a_meaning(shop: Shop) -> None:
    content = "key,title,priority\nSHOP-1,Pay,Blocker\nSHOP-2,Sign out,HIGH\nSHOP-3,Look,Blocker\n"
    shown = preview(shop, content)
    unknown = {"field": "priority", "value": "Blocker", "cases": 2}
    assert shown["unknown_values"] == [unknown | {"meaning": None}]
    assert outcomes(shown) == [("SHOP-1", "error"), ("SHOP-2", "new"), ("SHOP-3", "error")]
    assert messages(shown)[0] == (
        2,
        "The TMS has no priority called Blocker. Choose what it means.",
    )
    mapping = shown["mapping"] | {"values": {"priority": {"Blocker": "critical"}}}
    shown = preview(shop, content, mapping)
    assert shown["unknown_values"] == [unknown | {"meaning": "critical"}]
    apply(shop, content, mapping)
    found = [shop.call("sam", "GET", f"/SHOP-{n}")["priority"] for n in (1, 2, 3)]
    assert found == ["critical", "high", "critical"]


# AC4


def test_ac4_one_row_for_each_step(shop: Shop) -> None:
    content = read("steps_in_rows.csv")
    shown = preview(shop, content)
    assert set(shown["mapping"]["columns"].values()) == {
        *("key", "title", "preconditions", "priority", "action", "data", "expected")
    }
    mapping = shown["mapping"]
    mapping["columns"]["Area"] = "tag"
    assert [case["steps"] for case in preview(shop, content, mapping)["cases"]] == [3, 1, 1]
    apply(shop, content, mapping)
    pay = shop.call("sam", "GET", "/SHOP-T1")
    assert pay["preconditions"] == "A cart with\ntwo articles"
    assert pay["tags"] == ["area: checkout"]
    assert pay["steps"] == [
        step("Open the cart", "The total is shown"),
        step("Choose the card", 'The last "four" digits are shown', "Visa"),
        step("Confirm", "The order opens"),
    ]
    assert shop.call("sam", "GET", "/SHOP-T2")["title"] == "Cambiar la contraseña"
    assert shop.call("sam", "GET", "/TC-1")["title"] == "Look at the news"


def test_ac4_all_steps_numbered_in_one_cell(shop: Shop) -> None:
    content = read("steps_in_cells.csv")
    assert [case["steps"] for case in preview(shop, content)["cases"]] == [3, 1, 0]
    apply(shop, content)
    assert shop.call("sam", "GET", "/SHOP-1")["steps"] == [
        step("Open the cart", "The total is shown"),
        step("Choose the card\n   that was saved"),
        step("Confirm", "The order opens"),
    ]
    assert shop.call("sam", "GET", "/SHOP-2")["steps"] == [
        step("Select Sign out", "The start page opens")
    ]


def test_ac4_a_hundred_steps_stay_in_order(shop: Shop) -> None:
    cell = "\n".join(f"{n}) Do {n}" for n in range(1, 101))
    apply(shop, f'key,title,steps\nSHOP-1,Long,"{cell}"\n')
    assert [s["action"] for s in shop.call("sam", "GET", "/SHOP-1")["steps"]] == [
        f"Do {n}" for n in range(1, 101)
    ]


@pytest.mark.parametrize(
    ("action", "expected", "message"),
    [
        ("1. a\n3. b", "", "Action: Number 3 does not follow 1."),
        ("2. a\n3. b", "", "Action: The first number is 2, not 1."),
        ("1. a\n2. b", "It works", "Expected result: This is not numbered like the steps."),
        ("1. a\n2. b", "1. x\n5. y", "Expected result: There is no step 5."),
        ("1. a\n2. b", "2. x\n1. y", "Expected result: Number 1 does not follow 2."),
        ("1. a\n2.", "", "Step 2, Action: This is missing."),
        ("", "It works", "Step 1, Action: This is missing."),
        ("\n".join(f"{n}. a" for n in range(1, 102)), "", "Steps: At most 100 steps are possible."),
    ],
)
def test_steps_that_do_not_fit_together_are_an_error(
    shop: Shop, action: str, expected: str, message: str
) -> None:
    shown = preview(shop, f'title,steps,expected\nPay,"{action}","{expected}"\n')
    assert messages(shown) == [(2, message)]


def test_numbers_inside_a_step_stay_in_its_text() -> None:
    cells = layouts.StepParts("1. Look:\n  1. here\n  2. there\n2. Go", "", "1. x\n2. y")
    assert layouts.numbered_steps(cells) == [
        ("Look:\n  1. here\n  2. there", "", "x"),
        ("Go", "", "y"),
    ]


def test_rows_that_are_not_cases_are_counted_and_not_added_to_the_case_above(shop: Shop) -> None:
    content = "key,title,tags,action\nSHOP-1,Pay,,Open\n,,only a tag,\n,,,\n\n,,,Confirm\n"
    shown = preview(shop, content)
    assert (shown["skipped_rows"], len(shown["cases"])) == (2, 1)
    assert shown["cases"][0]["steps"] == 2
    apply(shop, content)
    assert shop.call("sam", "GET", "/SHOP-1")["tags"] == []


def test_a_step_before_any_case_and_a_row_that_says_something_else_are_errors(shop: Shop) -> None:
    content = (
        "key,title,priority,action\n"
        ",,,Lost\n"
        "SHOP-1,Pay,high,Open\n"
        "SHOP-1,Pay,low,Confirm\n"
        "SHOP-2,Look,low,Open,too many\n"
    )
    assert messages(preview(shop, content)) == [
        (2, "This step has no test case above it."),
        (2, "Title: This is missing."),
        (4, "priority is different from the first row of this test case, row 3."),
        (5, "This row has more cells than the header."),
    ]


# AC5


def change_title(shop: Shop) -> None:
    shop.call("mia", "PATCH", "/SHOP-1", {"revision": 1, "title": "Pay later"})


def archive(shop: Shop) -> None:
    shop.call("mia", "POST", "/SHOP-1/archive")


def take_key(shop: Shop) -> None:
    shop.create(key="SHOP-2")


def approve(shop: Shop, key: str = "SHOP-1") -> None:
    shop.call("mia", "POST", f"/{key}/submit-review", {"version": 1})
    created = shop.call("sam", "GET", f"/{key}")["created_at"]
    body = {"version": 1, "decision": "approve", "case_created_at": created}
    shop.call("leo", "POST", f"/{key}/reviews", body, status=201)


@pytest.mark.parametrize("change", [change_title, archive, take_key, approve])
def test_ac5_a_case_that_changed_since_the_preview_stops_the_import(
    shop: Shop, change: Callable[[Shop], None]
) -> None:
    shop.create(key="SHOP-1")
    content = "key,title\nSHOP-1,Pay now\nSHOP-2,New\n"
    shown = preview(shop, content)
    change(shop)
    before = rows_of_tables(shop.world)
    answer = send(shop, body_of(shown, content, skip_errors=True), "k")
    assert answer.status_code == 409
    assert answer.json()["error"]["code"] == "preview_outdated"
    assert rows_of_tables(shop.world) == before
    again = preview(shop, content)
    assert send(shop, body_of(again, content, skip_errors=True), "k").status_code == 200


def test_ac5_a_change_that_does_not_matter_does_not_stop_it(shop: Shop) -> None:
    shop.create(key="SHOP-1")
    content = "key,title\nSHOP-1,Pay now\n"
    shown = preview(shop, content)
    shop.call("mia", "PATCH", "/SHOP-1", {"revision": 1, "priority": "high"})
    assert send(shop, body_of(shown, content), "k").status_code == 200
    case = shop.call("sam", "GET", "/SHOP-1")
    assert (case["title"], case["priority"]) == ("Pay now", "high")


def test_ac5_another_file_or_mapping_than_in_the_preview_is_refused(shop: Shop) -> None:
    content = "title,extra\nPay,now\n"
    shown = preview(shop, content)
    for change in (
        {"content": "title,extra\nPay,later\n"},
        {"mapping": {"columns": {"title": "title", "extra": "tag"}}},
    ):
        answer = send(shop, body_of(shown, content) | change, str(uuid4()))
        assert answer.json()["error"]["code"] == "preview_outdated"
    assert shop.call("sam", "GET")["total"] == 0


def test_an_import_waits_for_a_case_that_is_being_saved(shop: Shop) -> None:
    """And then sees that it is no longer what the preview was about."""
    shop.create(key="SHOP-1")
    content = "key,title\nSHOP-1,Pay now\n"
    shown = preview(shop, content)
    with ThreadPoolExecutor(1) as pool:
        with shop.world.database.transaction() as session:
            session.execute(text("SELECT 1 FROM test_cases FOR UPDATE"))
            waiting = pool.submit(send, shop, body_of(shown, content), "k")
            wait_until_blocked(shop)
            session.execute(text("UPDATE test_cases SET title = 'Other', revision = 2"))
        assert waiting.result().json()["error"]["code"] == "preview_outdated"


# AC6


def test_ac6_rows_with_errors_are_only_skipped_when_that_is_wanted(shop: Shop) -> None:
    content = "key,title\nSHOP-1,Pay\nSHOP-2,\n"
    shown = preview(shop, content)
    answer = send(shop, body_of(shown, content), "k")
    assert (answer.status_code, answer.json()["error"]["code"]) == (409, "conflict")
    assert shop.call("sam", "GET")["total"] == 0
    # The same key can be used again, because nothing was imported with it.
    answer = send(shop, body_of(shown, content, skip_errors=True), "k")
    assert answer.json() == {
        "created": 1,
        "updated": 0,
        "unchanged": 0,
        "errors": 1,
        "skipped": [
            {
                "row": 3,
                "key": "SHOP-2",
                "title": "",
                "errors": [{"row": 3, "message": "Title: This is missing."}],
            }
        ],
    }


@pytest.mark.parametrize("fails", ["update", "create", "job"])
def test_ac6_a_failure_halfway_leaves_nothing(
    shop: Shop, monkeypatch: pytest.MonkeyPatch, fails: str
) -> None:
    shop.create(key="SHOP-1", tags=["old"])
    content = "key,title,tags\nSHOP-1,Pay now,new\nSHOP-2,Look,other\n"
    shown = preview(shop, content)
    before = rows_of_tables(shop.world)
    many, one = audit.record_many, audit.record

    def fail_many(session: Any, **values: Any) -> None:
        if values["action"] == f"test_case.{fails}":
            raise RuntimeError("halfway")
        many(session, **values)

    def fail_one(session: Any, **values: Any) -> None:
        if fails == "job" and values["action"] == "test_case.import":
            raise RuntimeError("at the end")
        one(session, **values)

    with monkeypatch.context() as patch:
        patch.setattr(audit, "record_many", fail_many)
        patch.setattr(audit, "record", fail_one)
        assert send(shop, body_of(shown, content), "k").status_code == 500
    assert rows_of_tables(shop.world) == before
    case = shop.call("sam", "GET", "/SHOP-1")
    assert (case["title"], case["tags"], case["revision"]) == ("Pay", ["old"], 1)
    assert send(shop, body_of(shown, content), "k").status_code == 200


# AC7


def test_ac7_the_same_request_at_the_same_moment_imports_once(shop: Shop) -> None:
    """Without keys in the file, a second import would create every case again."""
    content = "title\n" + "\n".join(f"Case {n}" for n in range(200))
    shown = preview(shop, content)
    body, count = body_of(shown, content), 6
    together = Barrier(count)

    def one(_: int) -> Any:
        together.wait()
        return send(shop, body, "same-key")

    with ThreadPoolExecutor(count) as pool:
        answers = list(pool.map(one, range(count)))
    assert [answer.status_code for answer in answers] == [200] * count
    assert {answer.text for answer in answers} == {answers[0].text}
    assert answers[0].json()["created"] == 200
    assert shop.call("sam", "GET")["total"] == 200
    with shop.world.database.transaction() as session:
        assert session.scalar(select(func.count()).select_from(ImportJob)) == 1
    assert shop.actions().count("import") == 1
    # Also much later, when the preview would no longer hold.
    shop.create(title="Another")
    assert send(shop, body, "same-key").json() == answers[0].json()


def test_ac7_two_imports_with_the_same_key_at_the_same_moment(shop: Shop) -> None:
    contents = ["title\nPay\n", "title\nLook\n"]
    bodies = [body_of(preview(shop, content), content) for content in contents]
    together = Barrier(2)

    def one(body: object) -> Any:
        together.wait()
        return send(shop, body, "same-key")

    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(one, bodies))
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    refused = next(answer for answer in answers if answer.status_code == 409)
    assert refused.json()["error"]["code"] == "idempotency_key_reused"
    assert shop.call("sam", "GET")["total"] == 1


def test_ac7_a_key_belongs_to_one_project(shop: Shop) -> None:
    other = shop.world.project("other", leo=Role.QA_LEAD)
    content = "title\nPay\n"
    body = body_of(preview(shop, content), content)
    assert send(shop, body, "k").status_code == 200
    answer = shop.world.client.post(
        f"/api/v1/projects/{other}/test-cases/import",
        json=body,
        headers=shop.headers["leo"] | {"Idempotency-Key": "k"},
    )
    assert answer.json()["created"] == 1


@pytest.mark.parametrize("key", [None, " ", "x" * 201])
def test_an_import_needs_an_idempotency_key(shop: Shop, key: str | None) -> None:
    answer = send(shop, body_of(preview(shop, "title\nPay\n"), "title\nPay\n"), key)
    assert (answer.status_code, answer.json()["error"]["code"]) == (422, "validation_error")


# AC8


def test_ac8_a_new_version_only_for_other_content(shop: Shop) -> None:
    same: Any = {"steps": [step("Open")], "preconditions": "Ready", "status": "draft"}
    for number in range(1, 6):
        shop.create(key=f"SHOP-{number}", title=f"Case {number}", tags=["a"], **same)
    content = (
        "key,title,preconditions,priority,tags,action\n"
        "SHOP-1,Case 1,Ready,medium,a,Open\n"
        "SHOP-2,Case 2,Ready,high,b,Open\n"
        "shop-3,Case 3!,Ready,low,b,Open\n"
        "SHOP-4,Case 4,Not ready,medium,a,Open\n"
        "SHOP-5,Case 5,Ready,medium,a,Close\n"
        "SHOP-6,Case 6,Ready,medium,a,Open\n"
    )
    shown = preview(shop, content)
    assert [(case["outcome"], case["changes"]) for case in shown["cases"]] == [
        ("unchanged", []),
        ("changed", ["priority", "tags"]),
        ("changed", ["title", "priority", "tags"]),
        ("changed", ["preconditions"]),
        ("changed", ["steps"]),
        ("new", []),
    ]
    apply(shop, content)
    cases = [shop.call("sam", "GET", f"/SHOP-{number}") for number in range(1, 7)]
    found = [(case["version"], case["revision"]) for case in cases]
    assert found == [(1, 1), (1, 2), (2, 2), (2, 2), (2, 2), (1, 1)]
    assert [case["updated_by"] for case in cases] == ["Mia", "Leo", "Leo", "Leo", "Leo", "Leo"]
    # The search finds the new words, and still those that did not change.
    for query, keys in {"not ready": [4], "close": [5], "open": [1, 2, 3, 4, 6]}.items():
        items = shop.call("sam", "GET", f"/search?q={query}&sort=title")["items"]
        assert [item["key"] for item in items] == [f"SHOP-{number}" for number in keys], query
    versions = shop.call("sam", "GET", "/SHOP-3/versions")
    assert [(v["version"], v["title"]) for v in versions] == [(2, "Case 3!"), (1, "Case 3")]


def test_ac8_without_a_key_it_gets_an_automatic_one_and_a_warning(shop: Shop) -> None:
    shop.create(key="TC-2", title="Has the next number")
    content = "key,title\n,First\nTC-3,Typed\n,Second\n"
    shown = preview(shop, content)
    assert (shown["warnings"], shown["without_key"]) == ([], 2)
    apply(shop, content)
    items = shop.call("sam", "GET", "/search?sort=newest")["items"]
    # In the order of the file, so the last one is the newest.
    assert [(item["key"], item["title"]) for item in items] == [
        ("TC-4", "Second"),
        ("TC-3", "Typed"),
        ("TC-1", "First"),
        ("TC-2", "Has the next number"),
    ]
    assert shop.create()["key"] == "TC-5"


def test_an_automatic_key_is_not_the_one_of_a_skipped_case(shop: Shop) -> None:
    apply(shop, "key,title\nTC-1,\n,Second\n", skip_errors=True)
    assert shop.call("sam", "GET", "/TC-2")["title"] == "Second"
    # The corrected file does not write over the other case.
    assert outcomes(preview(shop, "key,title\nTC-1,First\n")) == [("TC-1", "new")]


def test_ac8_a_prefix_makes_a_key_of_a_number(shop: Shop) -> None:
    content = "id,title\n12,Pay\nOTHER-1,Look\n"
    assert messages(preview(shop, content)) == [
        (2, "Key: 12 is only a number. Add a prefix, such as SHOP-.")
    ]
    mapping = {"columns": {"id": "key", "title": "title"}, "key_prefix": "SHOP-"}
    assert outcomes(preview(shop, content, mapping)) == [("SHOP-12", "new"), ("OTHER-1", "new")]


def test_the_key_of_a_deleted_case_can_be_used_again(shop: Shop) -> None:
    shop.create()
    shop.call("mia", "PATCH", "/TC-1", {"revision": 1, "priority": "high"})
    shop.call("leo", "DELETE", "/TC-1", status=204)
    content = "key,title\nTC-1,Back\n,Next\n"
    apply(shop, content)
    # Whoever still has the old one open cannot save over the new one.
    assert shop.call("sam", "GET", "/TC-1")["revision"] == 3
    assert shop.call("sam", "GET", "/TC-2")["title"] == "Next"


def test_a_key_twice_and_one_of_an_archived_case_are_errors(shop: Shop) -> None:
    shop.create(key="SHOP-9")
    shop.call("mia", "POST", "/SHOP-9/archive")
    content = "key,title\nSHOP-1,Pay\nSHOP-2,Look\nshop-1,Pay again\nSHOP-9,Old\n"
    shown = preview(shop, content)
    assert messages(shown) == [
        (2, "The key SHOP-1 is also used in row 4."),
        (4, "The key SHOP-1 is also used in row 2."),
        (5, "SHOP-9 is archived. Restore it first."),
    ]


# AC9


def test_ac9_a_field_without_a_column_stays_and_an_empty_cell_clears(shop: Shop) -> None:
    fields: Any = {
        "preconditions": "Ready",
        "priority": "high",
        "kind": "automated",
        "status": "active",
        "tags": ["smoke"],
        "steps": [step("Open", "Shown", "Visa")],
    }
    shop.create(key="SHOP-1", **fields)
    shop.create(key="SHOP-2", **fields)
    apply(shop, "key,title\nSHOP-1,Pay now\n")
    kept = shop.call("sam", "GET", "/SHOP-1")
    assert {name: kept[name] for name in fields} == fields
    apply(shop, f"{HEADER}SHOP-2,Pay,,,,,,,,,\n")
    cleared = shop.call("sam", "GET", "/SHOP-2")
    assert {name: cleared[name] for name in fields} == {
        "preconditions": "",
        "priority": "medium",
        "kind": "manual",
        "status": "draft",
        "tags": [],
        "steps": [],
    }


def test_ac9_the_preview_says_what_stays_and_what_goes(shop: Shop) -> None:
    fields: Any = {
        "preconditions": "Ready",
        "priority": "high",
        "tags": ["cart", "smoke"],
        "steps": [step("Open"), step("Pay")],
    }
    for number in range(1, 5):
        shop.create(key=f"SHOP-{number}", title="Pay", **fields)

    def told(content: str) -> list[tuple[int, list[str]]]:
        return [(case["steps"], case["notes"]) for case in preview(shop, content)["cases"]]

    # No column for steps, so they stay.
    content = "key,title,tags,priority\nSHOP-1,Pay,cart,\nSHOP-2,Pay,,medium\n"
    content += 'SHOP-3,Pay,"cart,smoke",high\nSHOP-9,New,,\n'
    assert told(content) == [
        (2, ["Its priority is empty in the file: high becomes medium.", "It loses the tag smoke."]),
        (2, ["It loses the tags cart, smoke."]),
        (2, []),
        (0, []),
    ]
    before = preview(shop, content)["preview_hash"]
    shop.call("mia", "PATCH", "/SHOP-3", {"revision": 1, "steps": [step("Open")]})
    assert told(content)[2] == (1, [])
    assert preview(shop, content)["preview_hash"] == before  # The import does the same as before.
    content = 'key,title,preconditions,action\nSHOP-4,Pay,"",\n'
    assert told(content) == [
        (0, ["Its preconditions will be empty.", "It has 2 steps now and 0 after."])
    ]
    apply(shop, content)
    left = shop.call("sam", "GET", "/SHOP-4")
    assert (left["preconditions"], left["steps"], left["tags"]) == ("", [], ["cart", "smoke"])


def test_ac9_a_part_of_the_steps_without_a_column_stays_too(shop: Shop) -> None:
    now = [step("Open", "Shown", "Visa"), step("Pay", "Paid", "10"), step("Leave", "", "Door")]
    shop.create(key="SHOP-1", steps=now)
    shop.create(key="SHOP-2", steps=now)
    content = (
        "key,title,action,expected\n"
        "SHOP-1,Pay,Open,Shown\n,,Pay,Not paid\n,,Leave,\n"
        "SHOP-2,Pay,Open,Shown\n,,Leave,\n"
    )
    shown = preview(shop, content)
    assert [case["notes"] for case in shown["cases"]] == [
        [],
        [
            "The file has no column for test data.",
            "1 removed or changed step loses its test data.",
            "It has 3 steps now and 2 after.",
        ],
    ]
    apply(shop, content)
    assert shop.call("sam", "GET", "/SHOP-1")["steps"] == [
        now[0],
        step("Pay", "Not paid", "10"),
        now[2],
    ]
    assert shop.call("sam", "GET", "/SHOP-2")["steps"] == [now[0], now[2]]


NO_COLUMN = "The file has no column for expected result."
MOVED = [step("Open", "Shown"), step("Pay", "Paid"), step("Leave", "Bye")]


@pytest.mark.parametrize(
    ("actions", "expected", "notes"),
    [
        # Moved steps take their results along.
        (["Pay", "Open", "Leave"], ["Paid", "Shown", "Bye"], []),
        # One was removed and one added. They have nothing to do with each other.
        (
            ["Pay", "Leave", "New"],
            ["Paid", "Bye", ""],
            [NO_COLUMN, "1 removed or changed step loses its expected result."],
        ),
        # Only a reworded one is left between two that are the same.
        (
            ["Open", "Pay by card", "Leave"],
            ["Shown", "Paid", "Bye"],
            [
                NO_COLUMN,
                "Step 2 has another action now and keeps the old expected result. "
                "Check that it fits.",
            ],
        ),
        (
            ["Open it", "Pay it", "Leave it"],
            ["Shown", "Paid", "Bye"],
            [
                NO_COLUMN,
                "Steps 1, 2, 3 have other actions now and keep the old expected result. "
                "Check that they fit.",
            ],
        ),
    ],
)
def test_kept_parts_stay_with_their_action(
    shop: Shop, actions: list[str], expected: list[str], notes: list[str]
) -> None:
    shop.create(key="S-1", steps=MOVED)
    content = f"key,title,action\nS-1,Pay,{actions[0]}\n" + "".join(
        f",,{action}\n" for action in actions[1:]
    )
    assert preview(shop, content)["cases"][0]["notes"] == notes
    apply(shop, content)
    steps = shop.call("sam", "GET", "/S-1")["steps"]
    assert [(item["action"], item["expected"]) for item in steps] == list(
        zip(actions, expected, strict=True)
    )


def test_kept_parts_of_the_same_action_stay_in_order(shop: Shop) -> None:
    now = [step("Wait", "One"), step("Open", "Shown"), step("Wait", "Two"), step("Wait", "Three")]
    shop.create(key="S-1", steps=now)
    apply(shop, "key,title,action\nS-1,Pay,Wait\n,,Look\n,,Open\n,,Wait\n,,Wait\n")
    steps = shop.call("sam", "GET", "/S-1")["steps"]
    assert [item["expected"] for item in steps] == ["One", "", "Shown", "Two", "Three"]


def test_each_case_says_how_its_steps_are_written(shop: Shop) -> None:
    content = (
        'key,title,steps\nS-1,A,"1. a\n2. b"\nS-2,B,"1. a\n2. b"\n,,stray\nS-3,C,Open\n,,Pay\n'
    )
    shown = preview(shop, content)
    assert [case["steps"] for case in shown["cases"]] == [2, 2, 2]
    assert [case["notes"] for case in shown["cases"]] == [
        [],
        [
            "Step 1 has several numbered lines. They stay one step, because this test case has "
            "more than one row with steps."
        ],
        [],
    ]
    apply(shop, content)
    steps = [shop.call("sam", "GET", f"/S-{n}")["steps"] for n in (1, 2, 3)]
    assert [[item["action"] for item in case] for case in steps] == [
        ["a", "b"],
        ["1. a\n2. b", "stray"],
        ["Open", "Pay"],
    ]


@pytest.mark.parametrize("action", ["3. Confirm", "3. Confirm\n   1. the price\n   2. the date"])
def test_one_step_with_a_number_of_its_own_keeps_its_text(shop: Shop, action: str) -> None:
    content = f'key,title,action\nS-1,A,1. Open\n,,2. Pay\nS-2,B,"{action}"\n'
    apply(shop, content)
    assert [item["action"] for item in shop.call("sam", "GET", "/S-2")["steps"]] == [action]


def test_the_preview_counts_cases_that_lose_or_move_parts_of_steps(shop: Shop) -> None:
    for number in (1, 2, 3, 4):
        shop.create(key=f"S-{number}", steps=MOVED)
    content = (
        "key,title,action\nS-1,Pay,Open\n,,Leave\nS-2,Pay,Open\n"
        "S-3,Pay,Open\n,,Pay by card\n,,Leave\nS-4,Pay,Open\n,,Pay\n,,Leave\n"
    )
    assert preview(shop, content)["warnings"] == [
        "2 cases lose test data or expected results, which the file has no column for.",
        "1 case keeps old test data or expected results with another action. Check that they fit.",
    ]


def test_an_action_that_looks_like_a_list_comes_back_from_an_export(shop: Shop) -> None:
    shop.create(key="S-1", steps=[step("1. a\n2. b", "1. c")])
    shop.create(key="S-2", steps=[step("1. a\n2. b"), step("1. Open")])
    content = export(shop)
    assert preview(shop, content)["counts"]["unchanged"] == 2
    # Without one of its columns it is no TMS export any more, but the steps have numbers.
    fewer = "\n".join(line.rpartition(",")[0] for line in content.split("\r\n") if line)
    assert [case["changes"] for case in preview(shop, fewer)["cases"]] == [[], []], fewer


def test_a_column_as_a_tag_adds_to_the_tags(shop: Shop) -> None:
    shop.create(key="SHOP-1", tags=["smoke"])
    content = "key,title,Area\nSHOP-1,Pay,Checkout\nSHOP-2,Look,\n"
    mapping = {"columns": {"key": "key", "title": "title", "Area": "tag"}}
    apply(shop, content, mapping)
    assert shop.call("sam", "GET", "/SHOP-1")["tags"] == ["area: checkout", "smoke"]
    assert shop.call("sam", "GET", "/SHOP-2")["tags"] == []
    assert preview(shop, content, mapping)["counts"]["unchanged"] == 2
    bad = preview(shop, 'title,Area\nPay,"a,b"\n', {"columns": {"title": "title", "Area": "tag"}})
    assert messages(bad) == [(2, "Tag Area: a,b: A tag cannot contain a comma.")]


def test_more_than_twenty_tags_with_those_it_has_are_an_error(shop: Shop) -> None:
    shop.create(key="SHOP-1", tags=[f"t{n}" for n in range(20)])
    mapping = {"columns": {"key": "key", "title": "title", "Area": "tag"}}
    shown = preview(shop, "key,title,Area\nSHOP-1,Pay,x\n", mapping)
    assert messages(shown) == [(2, "Tags: It would have 21. At most 20 are possible.")]


def test_several_columns_for_the_preconditions_have_their_names_in_front(shop: Shop) -> None:
    content = "title,Goal,Setup\nPay,See it,A cart\nLook,,A shop\nLeave,,\n"
    mapping = {"columns": {"title": "title", "Goal": "preconditions", "Setup": "preconditions"}}
    apply(shop, content, mapping)
    texts = [shop.call("sam", "GET", f"/TC-{n}")["preconditions"] for n in (1, 2, 3)]
    assert texts == ["Goal:\nSee it\n\nSetup:\nA cart", "Setup:\nA shop", ""]


# AC10


MB = 1024 * 1024


@pytest.fixture
def big(shop: Shop) -> Any:
    """The app with the limits it has by default. The tests otherwise use smaller ones."""
    with TestClient(create_app(make_settings(max_body_bytes=MB))) as client:
        shop.world.client = client
        yield shop


def full_of_quotes(size: int) -> str:
    """Many quotes and line breaks, which JSON makes longer, in few cases."""
    line = '""a""\n'
    cell = line * 700
    row = f'"Case with many signs","{cell}"\n'
    content = "title,Other\n" + row * ((size - 20) // len(row))
    return content + "\n" * (size - len(content))


def test_ac10_a_file_just_under_the_limit_is_accepted_and_one_over_it_is_not(big: Shop) -> None:
    content = full_of_quotes(5 * MB)
    assert len(content.encode()) == 5 * MB
    assert len(json.dumps(content)) > 8 * MB
    shown = preview(big, content)
    assert shown["counts"]["new"] > 1000
    error = preview(big, content + "\n", status=413)["error"]
    assert error["code"] == "payload_too_large"
    assert "5 MB" in error["message"]
    answer = send(big, body_of(shown, content + "\n"), "k")
    assert answer.status_code == 413


@pytest.mark.parametrize("chunked", [False, True])
def test_ac10_only_the_import_routes_take_so_much_and_not_more_than_twice(
    big: Shop, chunked: bool
) -> None:
    def post(path: str, size: int) -> int:
        def parts() -> Any:
            for _ in range(size // MB):
                yield b" " * MB

        content = parts() if chunked else b" " * size
        headers = big.headers["leo"] | {"Content-Type": "application/json"}
        return big.world.client.post(
            f"{big.url}{path}", content=content, headers=headers
        ).status_code

    # 422, because spaces are no JSON: it got past the limit.
    assert post("/import/preview", 10 * MB) == post("/import", 10 * MB) == 422
    assert post("/import/preview", 11 * MB) == post("/import", 11 * MB) == 413
    for path in ("", "/bulk-tags", "/import/other", "/TC-1/submit-review"):
        assert post(path, 2 * MB) == 413, path


@pytest.mark.parametrize("path", ["/import", "/import/preview"])
def test_a_large_file_is_only_read_from_someone_who_may_import(big: Shop, path: str) -> None:
    big.world.project("other", olga=Role.ADMIN)
    big.headers |= {"olga": big.world.login("olga"), "nobody": {}, "wrong": {}}
    big.headers["wrong"]["Authorization"] = "Bearer tms_wrong"

    def post(name: str, method: str = "POST") -> tuple[int, str]:
        answer = big.world.client.request(
            method,
            big.url + path,
            content=b" " * 2 * MB,
            headers=big.headers[name] | {"Origin": "http://localhost:5173"},
        )
        assert answer.headers["access-control-allow-origin"] == "http://localhost:5173"
        return answer.status_code, answer.json()["error"]["code"]

    assert post("nobody") == post("wrong") == (401, "unauthorized")
    assert post("mia") == post("sam") == (403, "forbidden")
    assert post("olga") == (404, "not_found")
    assert post("leo") == (422, "validation_error")
    for method in ("PATCH", "PUT", "DELETE"):
        assert post("leo", method) == (413, "payload_too_large")


def open_file(content: str, name: str = "cases.csv") -> FileContent:
    return _OpenFile(ImportFile.model_validate(file_of(content, name=name))).content


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ('"tags":[' + "1," * 200_000 + "1]", "Tags: Use at most 20 tags."),
        (",".join(f'"a{n}":0' for n in range(100_000)), "a0: The TMS has no such field."),
        (
            '"steps":[{"action":"x",' + ",".join(f'"a{n}":0' for n in range(100_000)) + "}]",
            "Step 1, a0: The TMS has no such field.",
        ),
        ('"steps":[' + "1," * 200_000 + "1]", "Steps: At most 100 steps are possible."),
    ],
)
def test_a_million_mistakes_do_not_take_all_memory(fields: str, message: str) -> None:
    content = f'{{"format":"bbm-tms-cases","version":1,"cases":[{{"title":"x",{fields}}}]}}'
    tracemalloc.start()
    try:
        [case] = open_file(content, "cases.json").cases
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert case.errors[0].message == message
    assert peak < 30 * MB


def test_short_rows_under_a_wide_header_are_quick(monkeypatch: pytest.MonkeyPatch) -> None:
    header = "title," + ",".join(f"c{n}" for n in range(499)) + "\n"
    started = time.monotonic()
    found = open_file(header + "a\n" + ",\n" * 250_000 + " ,x\n" * 50_000)
    assert time.monotonic() - started < 4  # It took 12 seconds.
    assert (len(found.cases), found.skipped_rows) == (1, 300_000)
    monkeypatch.setattr(reading, "MAX_ROWS", 3)
    assert len(open_file("title\na\nb\n").cases) == 2
    with pytest.raises(Invalid, match="more than 3 rows"):
        open_file("title\na\nb\nc\n")


def steps_file(layout: str, per_case: list[int]) -> tuple[str, str]:
    """A file with a case for each number, and that many steps in it."""
    numbers = [range(1, count + 1) for count in per_case]
    if layout == "rows":
        cases = ("t,a\n" + ",b\n" * (len(steps) - 1) for steps in numbers)
        return "title,action\n" + "".join(cases), "cases.csv"
    if layout == "cells":
        lists = ("\n".join(f"{number}. a" for number in steps) for steps in numbers)
        return "title,action\n" + "".join(f't,"{steps}"\n' for steps in lists), "cases.csv"
    if layout == "qase":
        lists = ("\n".join(f'{number}. ""a""' for number in steps) for steps in numbers)
        rows = (f'{key},t,"{steps}",,\n' for key, steps in enumerate(lists, 1))
        header = "v2.id,title,steps_actions,steps_data,steps_result\n"
        return header + "".join(rows), "SHOP-2027-01-01.csv"
    made = [{"title": "t", "steps": [{"action": "a"} for _ in steps]} for steps in numbers]
    return json.dumps({"format": "bbm-tms-cases", "version": 1, "cases": made}), "cases.json"


LAYOUTS = ["rows", "cells", "qase", "json"]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_50000_steps_are_accepted_and_one_more_is_not(layout: str) -> None:
    found = open_file(*steps_file(layout, [10] * 5000))
    assert len(found.cases) == 5000
    assert all(case.data and len(case.data.steps) == 10 for case in found.cases)
    with pytest.raises(Invalid, match="has 50,001 steps, and the limit is 50,000") as caught:
        open_file(*steps_file(layout, [100] * 499 + [99, 2]))
    assert caught.value.field == "content"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_case_with_too_many_steps_gets_none_and_does_not_count(layout: str) -> None:
    found = open_file(*steps_file(layout, [100] * 500 + [101]))
    assert [case.errors[0].message for case in found.cases if case.errors] == [
        "Steps: At most 100 steps are possible."
    ]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_far_too_many_steps_do_not_take_all_memory(layout: str) -> None:
    """Half a million of them took more than 600 MB in the server, of the 512 that it has."""
    content, name = steps_file(layout, [100] * 2000)
    tracemalloc.start()
    try:
        with pytest.raises(Invalid, match="has 200,000 steps"):
            open_file(content, name)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 60 * MB


def test_too_many_steps_are_refused_by_preview_and_import(big: Shop) -> None:
    content, _ = steps_file("rows", [100] * 501)
    message = "The file has 50,100 steps, and the limit is 50,000. Split it into smaller files."
    error = preview(big, content, status=422)["error"]
    assert (error["code"], error["message"]) == ("validation_error", message)
    body = file_of(content, {"columns": {"title": "title", "action": "action"}})
    answer = send(big, body | {"preview_hash": "x"}, str(uuid4()))
    assert (answer.status_code, answer.json()["error"]["message"]) == (422, message)
    # Without the column for the steps, no case gets any.
    shown = preview(big, content, {"columns": {"title": "title"}})
    assert shown["counts"]["new"] == 501


def test_ac10_at_most_5000_cases(shop: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shop.world.client.app.state.settings, "max_body_bytes", MB)  # type: ignore[attr-defined]
    content = "title\n" + "a\n" * 5000
    assert preview(shop, content)["counts"]["new"] == 5000
    error = preview(shop, content + "a\n", status=422)["error"]
    assert "more than 5,000 test cases" in error["message"]
    many = json.dumps({"format": "bbm-tms-cases", "version": 1, "cases": [{}] * 5001})
    error = preview(shop, many, name="cases.json", status=422)["error"]
    assert "more than 5,000 test cases" in error["message"]


# AC11. The browser reads the bytes. See `readFile` in the frontend for the encodings.


@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
@pytest.mark.parametrize("mark", ["", "\ufeff"])
def test_ac11_delimiters_and_a_byte_order_mark(shop: Shop, delimiter: str, mark: str) -> None:
    rows = [["key", "title", "tags"], ["SHOP-1", "Cambiar la contraseña; ya, hoy", "a"]]
    text_file = StringIO(newline="")
    csv.writer(text_file, delimiter=delimiter).writerows(rows)
    shown = preview(shop, mark + text_file.getvalue())
    assert [(c["key"], c["title"]) for c in shown["cases"]] == [
        ("SHOP-1", "Cambiar la contraseña; ya, hoy")
    ]


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("a.csv", "", "It is empty"),
        ("a.csv", "\n\n", "It is empty"),
        ("a.csv", "PK\x03\x04\x00\x00", "Save an Excel file as CSV"),
        ("a.csv", 'title\nPay\n"Look" at\n', "row 3, near line 3"),
        ("a.csv", 'title\n"Pay\n', "row 2"),
        ("a.csv", ",".join("abc" * 200), "more than 500 columns"),
        ("a.json", "{", "Look at line 1"),
        ("a.json", "[" * 100_000, "not complete or not correct"),
        ("a.json", "[]", "not an export of the TMS"),
        ("a.json", '{"format": "bbm-tms-cases", "version": 2, "cases": []}', "Another version"),
    ],
)
def test_a_file_that_cannot_be_read_says_why(
    shop: Shop, name: str, content: str, message: str
) -> None:
    error = preview(shop, content, name=name, status=422)["error"]
    assert error["code"] == "validation_error"
    assert error["message"].startswith(f"This file cannot be read as {name[2:].upper()}.")
    assert message in error["message"]


def test_a_file_without_cases_has_none(shop: Shop) -> None:
    shown = preview(shop, "key,title\n")
    assert (shown["cases"], shown["needs_title"]) == ([], False)


def test_text_that_cannot_be_stored_is_an_error_and_not_a_crash(shop: Shop) -> None:
    headers = shop.headers["leo"] | {"Content-Type": "application/json"}
    raw = '{"file_name": "a.csv", "format": "csv", "content": "title\\n\\ud800\\n"}'
    answer = shop.world.client.post(f"{shop.url}/import/preview", content=raw, headers=headers)
    assert answer.status_code == 422
    # Escaped once more, it only appears when the JSON inside is read.
    for sign in ("\\ud800", "\\u0000"):
        fields = '"title": "a@", "key": "a@", "b@": 1'.replace("@", sign)
        content = '{"format": "bbm-tms-cases", "version": 1, "cases": [{' + fields + "}]}"
        shown = preview(shop, content, name="a.json")
        assert shown["counts"]["error"] == 1, shown
        body = body_of(shown, content, "a.json", skip_errors=True)
        assert send(shop, body, str(uuid4())).status_code == 200


@pytest.mark.parametrize(
    "extra",
    [
        '"mapping": {"columns": {@}}',
        '"mapping": {"values": {"priority": {@}}}',
        '"mapping": {"values": {@}}',
        '"mapping": {@}',
        "@",
    ],
)
def test_a_flood_of_wrong_fields_is_one_error(big: Shop, extra: str) -> None:
    flood = ",".join(f'"a{n}":"b"' for n in range(100_000))
    raw = '{"file_name": "a.csv", "format": "csv", "content": "title", ' + extra.replace("@", flood)
    headers = big.headers["leo"] | {"Content-Type": "application/json"}
    tracemalloc.start()
    try:
        answer = big.world.client.post(
            f"{big.url}/import/preview", content=raw + "}", headers=headers
        )
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert answer.status_code == 422
    assert len(answer.json()["error"]["details"]) == 1
    assert peak < 40 * MB


def test_an_error_does_not_repeat_what_was_sent(shop: Shop) -> None:
    columns = {f"{n} {'x' * 200}": "wrong" for n in range(200)}
    error = preview(shop, "title\na\n", {"columns": columns}, status=422)["error"]
    assert len(error["details"]) == 100
    assert max(len(detail["field"]) for detail in error["details"]) < 130


def test_tokens_with_the_same_name_are_different_callers(shop: Shop) -> None:
    other = shop.world.project("other", boss=Role.ADMIN)
    check = who_may_import(shop.world.database, make_settings())
    callers = set()
    for project_id in (shop.id, other):
        _, token = make_token(shop.world, project_id, "nightly", "ci", "qa_lead")
        callers.add(check(Headers({"authorization": f"Bearer {token}"}), str(project_id)))
    assert len(callers) == 2


def test_a_mapping_that_cannot_be_stored_is_refused(shop: Shop) -> None:
    headers = shop.headers["leo"] | {"Content-Type": "application/json"}
    for mapping in (
        '{"columns": {"\\ud800": "title"}}',
        '{"columns": {"title": "title"}, "values": {"priority": {"\\ud800": "high"}}}',
    ):
        raw = (
            '{"file_name": "a.csv", "format": "csv", "content": "title\\nPay\\n", '
            f'"mapping": {mapping}, "preview_hash": "x"}}'
        )
        for path in ("/import", "/import/preview"):
            raw = raw if path == "/import" else raw.replace(', "preview_hash": "x"', "")
            answer = shop.world.client.post(
                shop.url + path, content=raw, headers=headers | {"Idempotency-Key": "k"}
            )
            assert answer.status_code == 422, answer.text


# AC12 to AC14


def test_ac12_an_export_has_exactly_the_cases_of_the_filtered_list(shop: Shop) -> None:
    other = shop.world.project("other", mia=Role.QA_ENGINEER)
    shop.world.client.post(
        f"/api/v1/projects/{other}/test-cases",
        json={"title": "Elsewhere", "tags": ["smoke"]},
        headers=shop.headers["mia"],
    )
    for number in range(1, 121):
        shop.create(title=f"Case {number}", tags=["smoke"] if number % 2 else [], priority="low")
    shop.create(title="Old", tags=["smoke"])
    shop.call("mia", "POST", "/TC-121/archive")
    for query in ("tags=smoke", "q=case 1", "archived=true", "priority=high", "sort=title"):
        keys: list[str] = []
        cursor = ""
        while cursor is not None:
            page = shop.call("sam", "GET", f"/search?{query}{cursor}")
            keys += [item["key"] for item in page["items"]]
            cursor = page["next_cursor"] and f"&cursor={page['next_cursor']}"
        assert [row["key"] for row in rows_of(export(shop, f"format=csv&{query}"))] == keys, query
        cases = json.loads(export(shop, f"format=json&{query}"))["cases"]
        assert [case["key"] for case in cases] == keys, query


def test_the_answer_to_an_export_is_a_file(shop: Shop) -> None:
    shop.create()
    for kind, content_type in {
        "csv": "text/csv; charset=utf-8",
        "json": "application/json",
    }.items():
        answer = shop.world.client.get(
            f"{shop.url}/export?format={kind}", headers=shop.headers["sam"]
        )
        assert answer.headers["content-type"] == content_type
        name = f'attachment; filename="web-shop-test-cases.{kind}"'
        assert answer.headers["content-disposition"] == name
    assert export(shop).startswith("\ufeffkey,title,")
    for query in ("", "?format=xml", "?format=csv&limit=5"):
        shop.call("sam", "GET", f"/export{query}", status=422)


NASTY = [
    "=1+1",
    "'=1+1",
    "''=1+1",
    "'plain",
    "+49 30 1234",
    "-1",
    "@home",
    "\tindented",
    "'\tindented",
    "\n=1+1",
    'say "hi", twice; ok',
    "two\nlines",
    "ends with a break\n",
    "  spaces  ",
    "contraseña 🎉",
    "1. looks like a list\n2. but is one step",
    "None",
    "back\\slash \\/",
    # A program that separates with the other sign starts a cell inside of these.
    "Result;=SUM(40+2)",
    "It works;=1+1",
    "x;=1+1;",
    "a,=1+1",
    "x;'=1+1,''=1+1",
    'x;"=1+1";y',
    'x, "\'=1+1",y',
    "x;\t=1+1;y",
    "x;\n=1+1\n;y",
    "x; +1+1, -1-1;@SUM(1)",
    "- a list\n- of things\n\n  - with more",
]
FORMATS = ["csv", "csv&separator=semicolon", "json"]


def kind_of(query: str) -> str:
    return query.partition("&")[0]


@pytest.mark.parametrize("query", FORMATS)
def test_ac13_any_text_comes_back_as_it_was(shop: Shop, query: str) -> None:
    for number, nasty in enumerate(NASTY, 1):
        shop.create(
            title=nasty,
            preconditions=nasty,
            steps=[step(nasty, nasty, nasty)] * (number % 3),
            tags=[tag] if (tag := nasty.replace(",", "")[:40]).strip() else [],
        )
    content = export(shop, f"format={query}")
    shown = preview(shop, content, name=f"cases.{kind_of(query)}")
    assert shown["layout"] == "tms"
    assert shown["counts"] == {"new": 0, "changed": 0, "unchanged": len(NASTY), "error": 0}
    assert (shown["unused_columns"], shown["skipped_rows"], shown["warnings"]) == ([], 0, [])


@pytest.mark.parametrize("query", FORMATS)
def test_ac13_the_sample_projects_come_back_unchanged(world: World, query: str) -> None:
    root = UserCreate(email="root@example.com", name="Root", password="correct horse battery")
    with world.database.transaction() as session:
        sample_data.seed(session, root)
    with world.database.transaction() as session:
        projects = session.execute(text("SELECT id, slug FROM projects ORDER BY id")).all()
        texts = "\n".join(
            session.scalars(text("SELECT title || steps_json::text FROM test_case_versions"))
        )
    assert "'=1+1" in texts and "shared_step_id" in texts and "contraseña" in texts
    headers = world.login("root")
    for project, slug in projects:
        url = f"/api/v1/projects/{project}/test-cases"
        content = world.client.get(f"{url}/export?format={query}", headers=headers).text
        body = file_of(content, name=f"{slug}.{kind_of(query)}")
        shown = world.client.post(f"{url}/import/preview", json=body, headers=headers).json()
        total = world.client.get(url, headers=headers).json()["total"]
        assert shown["counts"] == {"new": 0, "changed": 0, "unchanged": total, "error": 0}
        assert shown["warnings"] == []


def make_shared(shop: Shop) -> int:
    body = {"name": "Sign in", "steps": [step("Open the shop"), step("Sign in")]}
    made: int = shop.call("mia", "POST", "/../shared-steps", body, status=201)["id"]
    return made


def test_shared_steps_keep_their_link_unless_the_steps_differ(shop: Shop) -> None:
    shared = make_shared(shop)
    for number in (1, 2):
        shop.create(key=f"SHOP-{number}", steps=[{"shared_step_id": shared}, step("Pay")])
    content = export(shop).replace("SHOP-1,Pay,", "SHOP-1,Pay now,")
    content = content.replace("SHOP-2,,,,,,,3,Pay", "SHOP-2,,,,,,,3,Pay twice")
    shown = preview(shop, content)
    assert shown["warnings"] == [
        "1 case loses its link to shared steps, because the steps in the file differ."
    ]
    by_key = {case["key"]: case for case in shown["cases"]}
    assert by_key["SHOP-1"]["changes"] == ["title"]
    assert by_key["SHOP-2"]["notes"] == [
        "Its steps differ, so it loses its link to the shared steps."
    ]
    apply(shop, content)
    first, second = (shop.call("sam", "GET", f"/SHOP-{n}") for n in (1, 2))
    assert first["version"] == 2
    assert first["steps"][0]["shared_step_id"] == shared
    assert second["steps"] == [step("Open the shop"), step("Sign in"), step("Pay twice")]


def test_ac14_a_spreadsheet_runs_nothing(shop: Shop) -> None:
    formula = '=HYPERLINK("http://x")'
    shop.create(title=formula, preconditions="+1", steps=[step("-1", "@x", "\t=1")], tags=["=a"])
    [row] = rows_of(export(shop))
    assert row["title"] == f"'{formula}"
    cells = [row[name] for name in ("preconditions", "action", "expected", "data", "tags")]
    assert cells == ["'+1", "'-1", "'@x", "'\t'=1", "'=a"]
    assert all(cell[:1] not in tuple("=+-@\t\r\n") for cell in row.values() if cell)
    # Only files that the TMS made lose the sign again.
    assert preview(shop, "title\n'=1+1\n")["cases"][0]["title"] == "'=1+1"


def open_in_spreadsheet(content: str, separator: str) -> list[list[str]]:
    """What a spreadsheet program that separates with this sign makes of a file.

    Quotes only count at the start of a cell, where they keep separators and line breaks
    inside. Anywhere else they are ordinary signs, also after the closing one.
    """
    rows, cell, place, text = [[""]], "", 0, content.removeprefix("\ufeff")
    while place < len(text):
        sign = text[place]
        if sign == '"' and not cell and (place == 0 or text[place - 1] in separator + "\r\n"):
            place += 1
            while place < len(text):
                if text[place] == '"':
                    if text[place + 1 : place + 2] != '"':
                        break
                    place += 1
                cell += text[place]
                place += 1
        elif sign == separator or sign in "\r\n":
            if sign == "\r" and text[place + 1 : place + 2] == "\n":
                place += 1
            rows[-1][-1], cell = cell, ""
            if sign == separator:
                rows[-1].append("")
            else:
                rows.append([""])
        else:
            cell += sign
        place += 1
    rows[-1][-1] = cell
    return [row for row in rows if row != [""]]


def may_run(cell: str) -> bool:
    """Stricter than needed: also if the sign only comes after spaces or quotes.

    A closing quote after a line break can look like an opening one. Its cell then starts with
    the end of the row, which the file has itself, and the key of the next case, if there is
    one. That is safe.
    """
    if re.match(r"\r\n(?:[A-Z]|\Z)", cell):
        return False
    return cell[:1] in ("\t", "\r") or cell.lstrip('" \t\xa0\r\n')[:1] in tuple("=+-@")


SIGNS = {"comma": ",", "semicolon": ";"}


def test_the_strict_reader_finds_what_ran_in_excel() -> None:
    """Seen in Excel 16 with `;` on 2027-01-01, in an export without these guards."""
    content = "key,title\r\nLOG-1,Result;=SUM(40+2)\r\n"
    assert open_in_spreadsheet(content, ";") == [["key,title"], ["LOG-1,Result", "=SUM(40+2)"]]
    assert open_in_spreadsheet(content, ",")[1] == ["LOG-1", "Result;=SUM(40+2)"]
    assert may_run("=SUM(40+2)") and not may_run("'=SUM(40+2)")
    quoted = 'a;"b;""c""\nd";e"f;g"'
    assert open_in_spreadsheet(quoted, ";") == [["a", 'b;"c"\nd', 'e"f', 'g"']]


@pytest.mark.parametrize("separator", SIGNS)
def test_ac14_an_export_opens_in_columns_and_runs_nothing(shop: Shop, separator: str) -> None:
    nasty = [text for text in NASTY if text.strip()]
    for entry in nasty:
        shop.create(title=entry, preconditions=entry, steps=[step(entry, entry, entry)] * 2)
    shop.create(title="Tags", tags=["=a", "@b", "x;=1+1"])
    content = export(shop, f"format=csv&separator={separator}")
    assert content.startswith("\ufeffkey" + SIGNS[separator])
    rows = open_in_spreadsheet(content, SIGNS[separator])
    assert {len(row) for row in rows} == {11}
    assert len(rows) == 1 + 2 * len(nasty) + 1
    cells = {cell for row in rows for cell in row}
    assert {"contraseña 🎉", "two\nlines", "x;'=1+1;", "a,'=1+1"} <= cells
    for sign in SIGNS.values():
        assert not [c for row in open_in_spreadsheet(content, sign) for c in row if may_run(c)]


def test_ac13_and_ac14_hold_for_any_text() -> None:
    """Every text comes back exactly, and no program runs a part of it."""
    dice = random.Random(6)
    signs = [*",;\"'=+-@\t\n ", "a", "\xa0", "1"]
    texts = ["".join(dice.choices(signs, k=dice.randint(1, 9))) for _ in range(20_000)]
    assert [layouts.without_guard(layouts.with_guard(text)) for text in texts] == texts
    cases = [
        {name: "" for name in ("title", "preconditions", "priority", "kind", "status")}
        | {"key": "A-1", "title": a, "preconditions": b, "tags": [c], "steps": [step(d, e, f)]}
        for a, b, c, d, e, f in zip(*[iter(texts)] * 6, strict=False)
    ]
    for separator, own in SIGNS.items():
        content = _as_csv(cases, separator)  # type: ignore[arg-type]
        rows = open_in_spreadsheet(content, own)[1:]
        assert {len(row) for row in rows} == {11}
        cells = [[layouts.without_guard(row[place]) for place in (1, 2, 8)] for row in rows]
        assert cells == [
            [case["title"], case["preconditions"], case["steps"][0]["action"]]  # type: ignore[index]
            for case in cases
        ]
        for sign in (*SIGNS.values(), "\t"):
            # One file for each case, because a quote can swallow the rows below it.
            for case in cases:
                alone = open_in_spreadsheet(_as_csv([case], separator), sign)  # type: ignore[arg-type]
                assert not [cell for row in alone for cell in row if may_run(cell)], case
            together = open_in_spreadsheet(content, sign)
            assert not [cell for row in together for cell in row if may_run(cell)]


def test_guards_are_quick_for_a_cell_of_5_mb() -> None:
    started = time.monotonic()
    for part in ("\n", ";", " ", '"', "'", ";'=", "\t"):
        long = part * (5 * MB // len(part))
        assert layouts.without_guard(layouts.with_guard(long)) == long
    assert time.monotonic() - started < 20


@pytest.mark.parametrize("separator", SIGNS)
def test_a_filled_in_sample_file_keeps_every_sign(shop: Shop, separator: str) -> None:
    """Its headers start with a capital, so it is no export and has no `'` to remove."""
    names = [
        "Key",
        "Title",
        "Preconditions",
        "Priority",
        "Kind",
        "Status",
        "Tags",
        "Step",
        "Action",
        "Data",
        "Expected",
    ]
    texts = ["Try '+', '-', '=' and '@'", "'-5'; '+5'", "'=1+1"]
    file = StringIO(newline="")
    writer = csv.writer(file, delimiter=SIGNS[separator])
    writer.writerow(names)
    writer.writerow(["A-1", "Signs", "", "high", "manual", "active", "a, b", "1", *texts])
    shown = preview(shop, file.getvalue())
    assert shown["layout"] == "other"
    assert shown["mapping"]["columns"] == {name: name.lower() for name in names}
    apply(shop, file.getvalue())
    [made] = shop.call("leo", "GET", "/A-1")["steps"]
    assert [made["action"], made["data"], made["expected"]] == texts


@pytest.mark.parametrize("separator", SIGNS)
def test_an_export_that_was_edited_and_saved_changes_only_that(shop: Shop, separator: str) -> None:
    """A program saves with its own sign, and quotes only what needs it."""
    for entry in NASTY:
        if entry.strip():
            shop.create(title=entry, preconditions=entry, steps=[step(entry, entry)] * 2)
    shop.create(title="Reset the password", preconditions="a\n- contraseña; ok")
    rows = open_in_spreadsheet(export(shop, f"format=csv&separator={separator}"), SIGNS[separator])
    [row] = [row for row in rows if row[1] == "Reset the password"]
    row[1] = "Reset the forgotten password"
    file = StringIO(newline="")
    csv.writer(file, delimiter=SIGNS[separator]).writerows(rows)
    shown = preview(shop, file.getvalue())  # In Windows-1252 there is no mark in front.
    assert shown["counts"]["changed"] == 1
    assert shown["counts"]["new"] == shown["counts"]["error"] == 0
    [changed] = [case for case in shown["cases"] if case["outcome"] == "changed"]
    assert (changed["key"], changed["changes"]) == (row[0], ["title"])


# AC15


def test_ac15_only_leads_import_and_outsiders_find_nothing(shop: Shop) -> None:
    shop.world.user("olga")
    olga = shop.world.login("olga")
    good = "title\nPay\n"
    bodies = {"/import/preview": file_of(good), "/import": file_of(good) | {"preview_hash": "x"}}
    before = rows_of_tables(shop.world)
    for path, body in bodies.items():
        for name in ("mia", "sam"):
            assert shop.error(name, "POST", path, body, 403)["code"] == "forbidden"
        assert shop.world.client.post(shop.url + path, json=body, headers=olga).status_code == 404
    export_url = f"{shop.url}/export?format=csv"
    assert shop.world.client.get(export_url, headers=olga).status_code == 404
    assert shop.world.client.get(export_url).status_code == 401
    assert rows_of_tables(shop.world) == before
    for name in ("leo", "boss"):
        shop.call(name, "POST", "/import/preview", bodies["/import/preview"])


def test_ac15_a_token_needs_the_role_too(shop: Shop) -> None:
    content = "title\nPay\n"
    for role, status in (("qa_engineer", 403), ("qa_lead", 200)):
        body = {"name": role.replace("_", "-"), "kind": "ci", "role": role}
        token = shop.call("boss", "POST", "/../tokens", body, status=201)["token"]
        shop.headers[role] = {"Authorization": f"Bearer {token}"}
        shown = shop.call(role, "POST", "/import/preview", file_of(content), status=status)
    assert send(shop, body_of(shown, content), "k", "qa_lead").status_code == 200
    assert shop.world.audit()[-1].actor_ref == "ci:qa-lead"


def test_ac15_a_key_of_another_project_is_never_matched(shop: Shop) -> None:
    other = shop.world.project("other", mia=Role.QA_ENGINEER)
    url = f"/api/v1/projects/{other}/test-cases"
    mia = shop.headers["mia"]
    body = {"key": "SHOP-1", "title": "Theirs", "tags": ["smoke"]}
    assert shop.world.client.post(url, json=body, headers=mia).status_code == 201
    content = "key,title,tags\nSHOP-1,Ours,smoke\n"
    assert preview(shop, content)["counts"]["new"] == 1
    apply(shop, content)
    apply(shop, content.replace("Ours", "Ours again"))
    theirs = shop.world.client.get(f"{url}/SHOP-1", headers=mia).json()
    assert (theirs["title"], theirs["version"], theirs["revision"]) == ("Theirs", 1, 1)
    with shop.world.database.transaction() as session:
        wrong = text(
            "SELECT count(*) FROM test_case_tags l JOIN test_cases c ON c.id = l.test_case_id"
            " JOIN tags t ON t.id = l.tag_id WHERE c.project_id <> t.project_id"
        )
        assert session.scalar(wrong) == 0


def test_ac15_every_change_and_the_import_itself_are_in_the_audit_log(shop: Shop) -> None:
    shop.create(key="SHOP-1", tags=["old"])
    shop.create(key="SHOP-2")
    before = len(shop.world.audit())
    content = (
        "key,title,priority,tags\nSHOP-1,Pay now,high,new\nSHOP-2,Pay,medium,\n"
        "SHOP-3,Look,low,new\n"
    )
    apply(shop, content)
    rows = shop.world.audit()[before:]
    assert {(row.actor_ref, row.project_id) for row in rows} == {(f"user:{leo_id(shop)}", shop.id)}
    [job] = {row.entity_id for row in rows if row.entity_type == "import_job"}
    found = [(row.action, row.changes_json) for row in rows]
    assert found == [
        ("tag.create", {"name": "new"}),
        (
            "test_case.update",
            {
                "key": "SHOP-1",
                "title": {"from": "Pay", "to": "Pay now"},
                "priority": {"from": "medium", "to": "high"},
                "tags": {"from": ["old"], "to": ["new"]},
                "version": {"from": 1, "to": 2},
                "content": ["title"],
                "import_job": int(job),
            },
        ),
        (
            "test_case.create",
            {
                "key": "SHOP-3",
                "title": "Look",
                "priority": "low",
                "kind": "manual",
                "status": "draft",
                "tags": ["new"],
                "import_job": int(job),
            },
        ),
        (
            "test_case.import",
            {
                "file_name": "cases.csv",
                "created": 1,
                "updated": 1,
                "unchanged": 1,
                "errors": 0,
            },
        ),
    ]
    with shop.world.database.transaction() as session:
        stored = session.scalars(select(ImportJob)).one()
        assert (stored.file_name, stored.format, stored.size_bytes) == (
            "cases.csv",
            "csv",
            len(content),
        )
        assert (stored.created_count, stored.updated_count, stored.unchanged_count) == (1, 1, 1)


def leo_id(shop: Shop) -> int:
    with shop.world.database.transaction() as session:
        found = session.scalar(text("SELECT id FROM users WHERE email = 'leo@example.com'"))
    return int(found or 0)


def test_losing_the_role_while_waiting_for_the_lock_stops_the_import(shop: Shop) -> None:
    content = "title\nPay\n"
    shown = preview(shop, content)
    with ThreadPoolExecutor(1) as pool:
        with shop.world.database.transaction() as session:
            session.execute(text("SELECT 1 FROM projects FOR UPDATE"))
            waiting = pool.submit(send, shop, body_of(shown, content), "k")
            wait_until_blocked(shop)
            session.execute(
                text("UPDATE project_members SET role = 'viewer' WHERE user_id = :leo"),
                {"leo": leo_id(shop)},
            )
        assert waiting.result().status_code == 403
    assert shop.call("sam", "GET")["total"] == 0


# AC16


def test_a_repeated_import_needs_the_role_too(shop: Shop) -> None:
    body = body_of(preview(shop, "title\nPay\n"), "title\nPay\n")
    assert send(shop, body, "k").status_code == 200
    with shop.world.database.transaction() as session:
        session.execute(
            text(
                "UPDATE project_members SET role = 'viewer' WHERE user_id ="
                " (SELECT id FROM users WHERE email = 'leo@example.com')"
            )
        )
    assert send(shop, body, "k").status_code == 403


@pytest.mark.parametrize("what", ["export", "preview"])
@pytest.mark.parametrize("number", range(1, 9))
def test_what_is_read_fits_together(shop: Shop, what: str, number: int) -> None:
    """Another request changes the case between two statements."""
    before: dict[str, Any] = {"title": "Old", "tags": ["old"], "steps": [step("Old")]}
    after = {"title": "New", "tags": ["new"], "steps": [step("New")]}
    shop.create(key="S-1", **before)
    content = f"{HEADER}S-1,Old,,medium,manual,draft,old,1,Old,,\n"

    def change() -> None:
        shop.call("mia", "PATCH", "/S-1", {"revision": 1} | after)

    with after_statement(number, change) as was_changed:
        if what == "export":
            [case] = json.loads(export(shop, "format=json"))["cases"]
            assert {name: case[name] for name in before} in (before, after)
        else:
            [plan] = preview(shop, content)["cases"]
            assert plan["changes"] in ([], ["title", "steps", "tags"])
        if number <= 2:
            assert was_changed()


def test_ac16_approved_cases_with_other_content_need_a_new_review(shop: Shop) -> None:
    for number in range(1, 7):
        shop.create(key=f"SHOP-{number}", title=f"Case {number}")
        if number < 6:
            approve(shop, f"SHOP-{number}")
    shop.call("mia", "POST", "/SHOP-6/submit-review", {"version": 1})
    lines = [f"SHOP-{n},Case {n}{'!' if n != 5 else ''},high" for n in range(1, 7)]
    content = "key,title,priority\n" + "\n".join(lines)
    shown = preview(shop, content)
    assert shown["warnings"] == ["4 approved cases will need a new review."]
    marked = [case["key"] for case in shown["cases"] if case["notes"]]
    assert marked == ["SHOP-1", "SHOP-2", "SHOP-3", "SHOP-4"]
    apply(shop, content)
    reviews = [shop.call("sam", "GET", f"/SHOP-{n}")["review"] for n in range(1, 7)]
    # Another priority alone changes nothing, and a waiting case goes on waiting.
    assert [review["status"] for review in reviews] == [*["none"] * 4, "approved", "pending"]
    assert reviews[0]["approved_version"] == 1


# AC17


@pytest.fixture
def counted(shop: Shop, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Every statement that goes to the database, also those that `stream` sends itself."""
    statements: list[str] = []

    def count(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement)

    send_stream = psycopg.Cursor.stream

    def count_stream(self: Any, query: str, *args: Any, **options: Any) -> Any:
        statements.append(query)
        return send_stream(self, query, *args, **options)

    monkeypatch.setattr(psycopg.Cursor, "stream", count_stream)
    event.listen(shop.world.database.engine, "before_cursor_execute", count)
    yield statements
    event.remove(shop.world.database.engine, "before_cursor_execute", count)


def many_steps(start: int, count: int, word: str = "Open") -> str:
    lines = [HEADER]
    for number in range(start, start + count):
        case = f'Case {number},Ready,high,manual,active,"tag {number}, all"'
        for n in range(1, 6):
            fields = case if n == 1 else ",,,,,"
            cells = f"{n},{word} page {n} of {number},data {n},Shown {n}"
            lines.append(f"BIG-{number},{fields},{cells}\n")
    return "".join(lines)


def test_ac17_the_number_of_statements_does_not_grow_with_the_number_of_cases(
    big: Shop, counted: list[str]
) -> None:
    """New cases, with and without a key, changed ones, tags that come and go, and deleted keys."""
    taken: dict[str, list[int]] = {"preview": [], "new": [], "changed": [], "automatic": []}

    def measure(what: str, action: Callable[[], object]) -> None:
        counted.clear()
        action()
        taken[what].append(len(counted))

    start = 1
    for size in (3, 1200):
        content = many_steps(start, size)
        shown = preview(big, content)
        body = body_of(shown, content)
        measure("new", lambda body=body: send(big, body, str(uuid4())))  # type: ignore[misc]
        other = many_steps(start, size, "Close").replace(", all", ", other")
        measure("preview", lambda other=other: preview(big, other))  # type: ignore[misc]
        shown = preview(big, other)
        assert shown["counts"]["changed"] == size
        body = body_of(shown, other)
        measure("changed", lambda body=body: send(big, body, str(uuid4())))  # type: ignore[misc]
        plain = "title\n" + "Pay\n" * size
        body = body_of(preview(big, plain), plain)
        measure("automatic", lambda body=body: send(big, body, str(uuid4())))  # type: ignore[misc]
        start += size
    assert big.call("sam", "GET")["total"] == 2 * 1203
    for what, (few, many) in taken.items():
        assert few == many <= 30, taken
        assert what


def test_ac17_2000_cases_with_5_steps_take_under_20_seconds(big: Shop) -> None:
    content = many_steps(1, 2000)
    shown = preview(big, content)
    start = time.monotonic()
    answer = send(big, body_of(shown, content), "k")
    seconds = time.monotonic() - start
    assert answer.json()["created"] == 2000
    assert seconds < 20
    with big.world.database.transaction() as session:
        logged = select(func.count()).where(AuditLog.action == "test_case.create")
        assert session.scalar(logged) == 2000
        steps = text("SELECT sum(jsonb_array_length(steps_json)) FROM test_case_versions")
        assert session.scalar(steps) == 10_000
    assert preview(big, content)["counts"]["unchanged"] == 2000


def test_a_large_export_comes_back_unchanged(big: Shop) -> None:
    with big.world.database.transaction() as session:
        add_many_cases(session, big.id)
    content = export(big)
    assert preview(big, content)["counts"]["unchanged"] == 2000


# AC18 and AC19


def test_ac18_a_qase_export_is_recognised_with_the_whole_mapping(shop: Shop) -> None:
    name = "SHOP-2026-12-31.csv"
    content = read(name)
    shown = preview(shop, content, name=name)
    assert shown["layout"] == "qase"
    assert shown["mapping"] == {
        "columns": {
            "v2.id": "key",
            "title": "title",
            "description": "preconditions",
            "preconditions": "preconditions",
            "postconditions": "preconditions",
            "tags": "tags",
            "priority": "priority",
            "automation": "kind",
            "status": "status",
            "steps_actions": "action",
            "steps_result": "expected",
            "steps_data": "data",
            "suite": "suite",
        },
        "values": {
            "priority": {},
            "kind": {"is-not-automated": "manual"},
            "status": {"actual": "active"},
        },
        "key_prefix": "SHOP-",
    }
    assert (shown["suite_rows"], shown["skipped_rows"]) == (3, 0)
    assert shown["counts"] == {"new": 3, "changed": 0, "unchanged": 0, "error": 0}
    # AC19: only what is really used, and the usual "no" and "classic" are not.
    assert shown["unused_columns"] == [
        {"name": "severity", "cases": 3},
        {"name": "type", "cases": 3},
        {"name": "behavior", "cases": 3},
        {"name": "is_flaky", "cases": 1},
        {"name": "layer", "cases": 3},
    ]
    apply(shop, content, name=name)
    case = shop.call("sam", "GET", "/SHOP-1")
    assert case["title"] == "Añadir un artículo al carrito"
    assert case["preconditions"] == (
        'Description:\nChecks "article 1" in the cart / basket\n\n'
        "Preconditions:\nThe shop is open.\nA customer is signed in.\n\n"
        "Postconditions:\nEmpty the cart."
    )
    assert (case["kind"], case["status"], case["priority"]) == ("manual", "active", "medium")
    assert case["tags"] == ["suite: ui/test_cart.py"]
    assert case["steps"] == [
        step('Open `/cart` and press "Pay".', "The form asks for the contraseña"),
        step("Enter the card number.", "The order is confirmed", "4242 4242 4242 4242"),
    ]
    last = shop.call("sam", "GET", "/SHOP-3")
    assert (last["preconditions"], last["tags"]) == ("", ["cart", "smoke", "suite: api"])
    assert preview(shop, content, name=name)["counts"]["unchanged"] == 3


def test_ac18_a_file_as_large_as_the_real_one(big: Shop) -> None:
    """An invented one. The user's own export is not in the repository."""
    content = qase_file.large()
    shown = preview(big, content, name="SHOP-2026-12-31.csv")
    assert shown["counts"] == {"new": 499, "changed": 0, "unchanged": 0, "error": 0}
    assert shown["suite_rows"] == 84
    assert sum(case["steps"] for case in shown["cases"]) == 3120
    apply(big, content, name="SHOP-2026-12-31.csv")
    with big.world.database.transaction() as session:
        rows = session.execute(
            select(CaseRow.key_code, VersionRow.steps_json).join(
                VersionRow, VersionRow.test_case_id == CaseRow.id
            )
        ).all()
        suites = session.scalar(text("SELECT count(*) FROM tags WHERE name LIKE 'suite: ui/%'"))
    assert suites == 81
    for key, steps in rows:
        number = int(key.removeprefix("SHOP-"))
        wanted = qase_file.steps_of(number, qase_file.step_count(number))
        assert {part: [item[part] for item in steps] for part in wanted} == wanted, key


def test_ac18_the_suite_can_be_left_out_and_others_can_become_tags(shop: Shop) -> None:
    content = qase_file.file(
        [
            qase_file.case(1, 3, "deep", 2, type="Security"),
            qase_file.suite(1, "ui"),
            qase_file.suite(2, "cart", 1),
        ]
    )
    shown = preview(shop, content, name="SHOP-2026-12-31.csv")
    mapping = shown["mapping"]
    mapping["columns"]["type"] = "tag"
    apply(shop, content, mapping)
    tags = shop.call("sam", "GET", "/SHOP-1")["tags"]
    assert tags == ["suite: ui/cart/deep", "type: security"]
    del mapping["columns"]["suite"]
    shown = preview(shop, content, mapping)
    unused = {column["name"] for column in shown["unused_columns"]}
    assert unused >= {"suite", "suite_id", "suite_parent_id"}


@pytest.mark.parametrize(
    ("cells", "message"),
    [
        ({"steps_type": "gherkin"}, "Steps of the type gherkin are not supported, only classic."),
        (
            {"steps_actions": qase_file.cell(["a", "b"])},
            "The step numbers of the actions, data and results do not match.",
        ),
        (
            {"steps_actions": "1. Open"},
            "steps_actions: Step 1 is not written as a number and a text in quotes.",
        ),
        ({"steps_actions": '1. "a"\n3. "b"'}, "steps_actions: Number 3 does not follow 1."),
        ({"automation": "maybe"}, "The TMS has no kind called maybe. Choose what it means."),
    ],
)
def test_ac18_what_the_layout_does_not_say_is_an_error_and_not_guessed(
    shop: Shop, cells: dict[str, str], message: str
) -> None:
    row = qase_file.case(1, 1, "api")
    for name, value in cells.items():
        row[qase_file.COLUMNS.index(name)] = value
    shown = preview(shop, qase_file.file([row]), name="SHOP-2026-12-31.csv")
    assert messages(shown) == [(2, message)]


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("ui/test_cart.py", None),
        ("x" * 43, None),
        # As much of the end as there is room for.
        (
            "regression/shop/payment/saved card/and the rest of it",
            "…/saved card/and the rest of it",
        ),
        ("regression tests/the last part is not too long 1", "…/the last part is not too long 1"),
        ("shop/" + "a long name " * 5 + "ends here", "…a long name a long name ends here"),
        ("checkout, payment", "checkout; payment"),
        ("UI/Cart", "ui/cart"),
        ("ui/two  spaces", "ui/two spaces"),
        ("ui/cart ~abcdef", "ui/cart ~abcdef"),
    ],
)
def test_a_suite_keeps_the_end_of_its_path(path: str, text: str | None) -> None:
    tag = layouts.suite_tag(path)
    assert TypeAdapter(TagName).validate_python(tag) == tag
    if text is None:
        assert tag == f"suite: {path}"
    else:
        assert re.fullmatch(rf"suite: {re.escape(text)} ~[a-z2-7]{{6}}", tag), tag


def test_no_two_suites_have_the_same_tag() -> None:
    long = "a very long name of a suite that does not fit"
    paths = [
        *(f"{first}/{long}" for first in ("one", "two", "One", "one ")),
        *("a,b", "a;b", "a, b", "A;b", "a; b", "a b", "a  b", "é", "e\u0301", "É"),
        *("…/b", "x/b", ",", ";", "İ", "i\u0307", "ß" * 50, "ß" * 51, "\u0301" * 60),
    ]
    paths += [layouts.suite_tag(path).removeprefix("suite: ") for path in paths]
    tags = {path: layouts.suite_tag(path) for path in paths}
    assert len(set(tags.values())) == len(tags)
    for tag in tags.values():
        assert TypeAdapter(TagName).validate_python(tag) == tag


def test_shortened_suites_are_shown_once_and_stay_the_same(shop: Shop) -> None:
    long = "Regression/Payment with a saved card, and a discount code"
    name = "SHOP-2026-12-31.csv"
    rows = [
        *(qase_file.case(number, 1, long) for number in (1, 2, 3)),
        qase_file.case(4, 2, "Checkout"),
        qase_file.case(5, 3, "api"),
    ]
    shown = preview(shop, qase_file.file(rows), name=name)
    assert shown["counts"]["new"] == 5
    tags = [layouts.suite_tag(path) for path in (long, "Checkout")]
    assert shown["suite_tags"] == [
        {"path": long, "tag": tags[0], "cases": 3},
        {"path": "Checkout", "tag": tags[1], "cases": 1},
    ]
    apply(shop, qase_file.file(rows), name=name)
    found = [shop.call("sam", "GET", f"/SHOP-{n}")["tags"][-1] for n in (1, 4, 5)]
    assert found == [*tags, "suite: api"]
    # A later export has more suites, in another order, which look like these.
    others = [qase_file.case(6, 4, "checkout"), qase_file.case(7, 5, long.replace(",", ";"))]
    later = qase_file.file([*others, *reversed(rows)])
    assert preview(shop, later, name=name)["counts"] == {
        "new": 2,
        "changed": 0,
        "unchanged": 5,
        "error": 0,
    }
    apply(shop, later, name=name)
    all_tags = [item["name"] for item in shop.tags("sam") if item["name"].startswith("suite: ")]
    assert len(all_tags) == 5


def test_the_tags_of_suites_are_part_of_what_the_preview_promises(
    shop: Shop, monkeypatch: pytest.MonkeyPatch
) -> None:
    content, name = qase_file.file([qase_file.case(1, 1, "a,b")]), "SHOP-2026-12-31.csv"
    shown = preview(shop, content, name=name)
    monkeypatch.setattr(layouts, "_hash", lambda _: "aaaaaa")
    refused = send(shop, body_of(shown, content, name), "k")
    assert refused.json()["error"]["code"] == "preview_outdated"
    # If two ever had the same mark, the second one would be an error.
    content = qase_file.file([qase_file.case(1, 1, "a,b"), qase_file.case(2, 2, "a, b")])
    monkeypatch.setattr(layouts, "suite_tag", lambda _: "suite: same ~aaaaaa")
    assert messages(preview(shop, content, name=name)) == [
        (3, "This suite would get the tag suite: same ~aaaaaa of another one. Rename one of them.")
    ]


def test_an_endless_path_of_a_suite_is_an_error(shop: Shop) -> None:
    rows = [qase_file.suite(n, "x" * 500, n + 1) for n in range(1, 50)]
    shown = preview(shop, qase_file.file([*rows, qase_file.case(1, 1, "a", 2)]), name="S-1.csv")
    assert (51, "The path of the suite is longer than 2,000 characters.") in messages(shown)


def test_tags_of_other_columns_are_not_shortened(shop: Shop) -> None:
    content = qase_file.file([qase_file.case(1, 1, "ui", tags="x" * 51, type="a,b")])
    mapping = preview(shop, content, name="SHOP-2026-12-31.csv")["mapping"]
    mapping["columns"]["type"] = "tag"
    assert messages(preview(shop, content, mapping)) == [
        (2, f"Tag {'x' * 51}: A tag has at most 50 characters."),
        (2, "Tag type: a,b: A tag cannot contain a comma."),
    ]


def test_suites_that_go_round_in_a_circle_end(shop: Shop) -> None:
    rows = [qase_file.suite(1, "a", 2), qase_file.suite(2, "b", 1), qase_file.case(1, 1, "a", 2)]
    apply(shop, qase_file.file(rows), name="SHOP-2026-12-31.csv")
    assert shop.call("sam", "GET", "/SHOP-1")["tags"] == ["suite: b/a"]


def test_ac19_columns_with_content_that_is_not_imported_are_listed(shop: Shop) -> None:
    content = (
        "title,Owner,Empty,action,Comment,Comment\n"
        "Pay,Mia,,Open,,x\n,,,Close,late,\nLook,Leo, ,Open,,\n"
    )
    assert preview(shop, content)["unused_columns"] == [
        {"name": "Owner", "cases": 2},
        {"name": "Comment", "cases": 1},
        {"name": "Comment (2)", "cases": 1},
    ]


# JSON


def test_a_json_file_with_other_fields_says_so(shop: Shop) -> None:
    def content(**fields: object) -> str:
        data = {"format": "bbm-tms-cases", "version": 1, "cases": [{"title": "Pay"} | fields]}
        return json.dumps(data)

    for fields, message in {
        json.dumps({"titel": "x"}): "titel: The TMS has no such field.",
        json.dumps({"title": 5}): "Title: Input should be a valid string",
        json.dumps({"steps": [{"action": ""}]}): "Step 1, Action: This is missing.",
        json.dumps({"steps": [{"shared_step_id": 1}]}): (
            "Steps: A file has the full text of the steps, not shared steps."
        ),
    }.items():
        shown = preview(shop, content(**json.loads(fields)), name="a.json")
        assert messages(shown) == [(1, message)]
    error = preview(shop, content(), {"columns": {"a": "title"}}, "a.json", status=422)["error"]
    assert error["message"] == "A JSON file has no columns to choose."
    shop.create(key="SHOP-1", tags=["kept"], priority="high")
    apply(shop, content(key="shop-1", title="Pay now"), name="a.json")
    case = shop.call("sam", "GET", "/SHOP-1")
    assert (case["title"], case["tags"], case["priority"]) == ("Pay now", ["kept"], "high")


def test_step_numbers_out_of_order_are_mentioned(shop: Shop) -> None:
    content = f"{HEADER}SHOP-1,Pay,,,,,,2,Second,,\nSHOP-1,,,,,,,1,First,,\n"
    [case] = preview(shop, content)["cases"]
    assert case["notes"] == [
        "The step numbers are not in order. The order of the rows counts, not the numbers."
    ]
