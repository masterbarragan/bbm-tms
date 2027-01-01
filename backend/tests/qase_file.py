"""An export as Qase makes it, after "Qase layout" in docs/specs/S06-import-and-export.md.

All content is invented. The order of the columns after the first is too, and the spec does
not name the last one.
"""

import csv
import json
from io import StringIO

COLUMNS = [
    *("v2.id", "title", "description", "preconditions", "postconditions", "tags", "priority"),
    *("severity", "type", "behavior", "automation", "status", "is_flaky", "layer", "steps_type"),
    *("steps_actions", "steps_result", "steps_data", "milestone", "suite_id", "suite_parent_id"),
    *("suite", "suite_without_cases", "parameters", "is_muted", "not_named_in_the_spec"),
]


def cell(texts: list[str]) -> str:
    """One numbered line for each step, in quotes and escaped, also the slashes."""
    lines = (json.dumps(text, ensure_ascii=False).replace("/", "\\/") for text in texts)
    return "\n".join(f"{number}. {line}" for number, line in enumerate(lines, 1))


def case(number: int, suite: int, name: str, parent: int | str = "", **cells: str) -> list[str]:
    values = {
        "v2.id": str(number),
        "title": f"Prüfen, ob Artikel {number} im Warenkorb liegt",
        "description": f'Checks "article {number}" in the cart / basket',
        "preconditions": "The shop is open.\nA customer is signed in." if number % 2 else "None",
        "postconditions": "Empty the cart." if number % 5 < 3 else "None",
        "tags": "smoke, cart" if number % 3 == 0 else "",
        "priority": ("high", "medium", "low")[number % 3],
        "severity": "major",
        "type": "functional",
        "behavior": "positive",
        "automation": "automated" if number % 4 == 0 else "is-not-automated",
        "status": "actual",
        "is_flaky": "no",
        "is_muted": "no",
        "layer": "e2e",
        "steps_type": "classic",
        "steps_actions": cell(["Open `/cart`"]),
        "steps_result": cell(["The cart is shown"]),
        "steps_data": cell([""]),
        "suite_id": str(suite),
        "suite_parent_id": str(parent),
        "suite": name,
    } | cells
    return [values.get(column, "") for column in COLUMNS]


def suite(number: int, name: str, parent: int | str = "") -> list[str]:
    """Shorter than the header: what comes after the last cell is left out."""
    values = {
        "suite_id": str(number),
        "suite_parent_id": str(parent),
        "suite": name,
        "suite_without_cases": "1",
    }
    row = [values.get(column, "") for column in COLUMNS]
    return row[: COLUMNS.index("suite_without_cases") + 1]


def file(rows: list[list[str]]) -> str:
    text = StringIO(newline="")
    csv.writer(text).writerows([COLUMNS, *rows])
    return text.getvalue()


def steps_of(number: int, count: int) -> dict[str, list[str]]:
    return {
        "action": [f'Open `/cart/{number}` and press "Pay" {n}.' for n in range(1, count + 1)],
        "expected": [f"Line {n}\nshows contraseña C:\\{number}" for n in range(1, count + 1)],
        "data": [f"{n} €" if n % 2 else "" for n in range(1, count + 1)],
    }


def step_count(number: int) -> int:
    return 7 if number <= 126 else 6


def large() -> str:
    """499 cases in 81 suites, 84 suite rows and 3,120 steps."""
    rows = [suite(n, "ui" if n == 1 else f"test_{n}.py", "" if n == 1 else 1) for n in range(1, 85)]
    for number in range(1, 500):
        steps = steps_of(number, step_count(number))
        inside = 2 + number % 81
        rows.insert(
            number * 7 % len(rows),
            case(
                number,
                inside,
                f"test_{inside}.py",
                1,
                steps_actions=cell(steps["action"]),
                steps_result=cell(steps["expected"]),
                steps_data=cell(steps["data"]),
            ),
        )
    return file(rows)
