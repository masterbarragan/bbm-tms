"""The kinds of files the import knows, and what is special about each."""

import base64
import hashlib
import json
import re
from collections.abc import Collection, Sequence
from collections.abc import Mapping as MappingType
from typing import NamedTuple

from tms.features.case_transfer.schemas import Layout, Mapping, Separator, Target, Values
from tms.features.tags.schemas import MAX_NAME, clean_tag

TMS_COLUMNS: tuple[Target, ...] = (
    "key",
    "title",
    "preconditions",
    "priority",
    "kind",
    "status",
    "tags",
    "step",
    "action",
    "data",
    "expected",
)
"""The header of an export. Exactly these columns mean that the TMS made the file."""
SEPARATORS: dict[Separator, str] = {"comma": ",", "semicolon": ";"}
"""A spreadsheet program shows columns only if the file has the sign of the computer's region."""


def find_layout(headers: Sequence[str]) -> Layout:
    if tuple(headers) == TMS_COLUMNS:
        return "tms"
    if headers[0] == QASE_KEY and {"title", *QASE_STEPS} <= set(headers):
        return "qase"
    return "other"


# A spreadsheet program may run a cell that starts with one of `=+-@`, a tab or a carriage
# return. One that separates with another sign than the file starts a new cell after every `,`,
# `;` or tab in a text, and a new row after every line break, because it only minds quotes at the
# start of a cell. So each of these places in a text counts as the start of a cell.
_START = r"(?:\A|(?<=[,;\t\r\n]))"
# What may come before the sign: spaces, and quotes that the program takes away. Another `'` is
# the text's own.
_BEFORE = r"[ \f\v\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\"']*+"
_RISKY = rf"(?={_BEFORE}[=+\-@\t\r])"
# A line break in front of the whole cell counts too. In the middle it would be every empty line.
_BREAK = r"(?='*\n)"
_UNGUARDED = re.compile(rf"{_START}{_RISKY}|\A{_BREAK}")
_GUARDED = re.compile(rf"{_START}'{_RISKY}|\A'{_BREAK}")


def with_guard(cell: str) -> str:
    """A `'` keeps a spreadsheet program from running any part of the text.

    Every risky place gets one, also if the text has such a `'` itself. Otherwise reading the
    file again could not tell the two apart. A place stays risky in this sense with the `'`, so
    `without_guard` finds the same places and takes exactly one from each.
    """
    return _UNGUARDED.sub("'", cell)


def without_guard(cell: str) -> str:
    return _GUARDED.sub("", cell)


# Steps


class StepParts(NamedTuple):
    action: str
    data: str
    expected: str


class StepsProblem(ValueError):
    """The steps in the cells of a case do not fit together."""


_NUMBERED = re.compile(r"([ \t]*)([0-9]{1,4})[.)](?:[ \t]+(.*)|$)")


def _numbered(text: str, what: str, *, every: bool) -> dict[int, str] | None:
    """The texts by their numbers, or None if the cell does not start with a number.

    A line without a number belongs to the text above it. A number that is indented further
    does too: it counts something inside a step.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n").split("\n")
    first = _NUMBERED.fullmatch(lines[0])
    if first is None:
        return None
    found: dict[int, list[str]] = {}
    last = 0
    for line in lines:
        match = _NUMBERED.fullmatch(line)
        if match is None or match[1] != first[1]:
            found[last].append(line)
            continue
        number = int(match[2])
        if number <= last or (every and number != last + 1):
            raise StepsProblem(
                f"{what}: Number {number} does not follow {last}."
                if last
                else f"{what}: The first number is {number}, not 1."
            )
        found[number] = [match[3] or ""]
        last = number
    return {number: "\n".join(parts).strip() for number, parts in found.items()}


def has_several_numbers(text: str) -> bool:
    return sum(1 for line in text.splitlines() if _NUMBERED.fullmatch(line)) > 1


def has_one_other_number(text: str) -> bool:
    """Whether it starts with a number other than 1 and no line goes on counting. It is a
    step of its own then, and no list."""
    found = [_NUMBERED.fullmatch(line) for line in text.strip("\r\n").splitlines()]
    first = found[0] if found else None
    if first is None or int(first[2]) == 1:
        return False
    return not any(match and match[1] == first[1] for match in found[1:])


def numbered_steps(cells: StepParts) -> list[StepParts]:
    """One row with all steps of a case, numbered inside the cells. Without numbers it is one."""
    if has_one_other_number(cells.action):  # One row of a file with a row for each step.
        return [cells]
    actions = _numbered(cells.action, "Action", every=True)
    if actions is None:
        return [cells]
    others: list[dict[int, str]] = []
    for text, what in ((cells.data, "Test data"), (cells.expected, "Expected result")):
        texts = _numbered(text, what, every=False) if text.strip() else {}
        if texts is None:
            if len(actions) > 1:
                raise StepsProblem(f"{what}: This is not numbered like the steps.")
            texts = {1: text}
        if extra := sorted(texts.keys() - actions.keys()):
            raise StepsProblem(f"{what}: There is no step {extra[0]}.")
        others.append(texts)
    data, expected = others
    return [
        StepParts(action, data.get(number, ""), expected.get(number, ""))
        for number, action in actions.items()
    ]


# Qase

QASE_KEY = "v2.id"
QASE_STEPS = ("steps_actions", "steps_data", "steps_result")
QASE_SUITE = "suite"
QASE_SUITE_PARTS = (QASE_SUITE, "suite_id", "suite_parent_id")
_QASE_TEXTS = ("description", "preconditions", "postconditions")
_QASE_USUAL = ("is_flaky", "is_muted", "milestone", "parameters", "steps_type")
_QASE_COLUMNS: dict[str, Target] = {
    QASE_KEY: "key",
    "title": "title",
    "tags": "tags",
    "priority": "priority",
    "description": "preconditions",
    "preconditions": "preconditions",
    "postconditions": "preconditions",
    "automation": "kind",
    "status": "status",
    QASE_SUITE: "suite",
    "steps_actions": "action",
    "steps_data": "data",
    "steps_result": "expected",
}


def cell_at(cells: Sequence[str], place: int) -> str:
    """A row can be shorter than the header."""
    return cells[place] if place < len(cells) else ""


def qase_value(places: MappingType[str, int], cells: Sequence[str], name: str) -> str:
    return cell_at(cells, places[name]).strip() if name in places else ""


def is_suite(places: MappingType[str, int], cells: Sequence[str]) -> bool:
    return qase_value(places, cells, "suite_without_cases") == "1"


def is_qase_none(name: str, text: str) -> bool:
    return name in _QASE_TEXTS and text.strip() == "None"


def qase_ignored(name: str) -> frozenset[str]:
    """What these columns hold when nobody set anything. Leaving that out loses nothing."""
    return frozenset({"no", "classic"}) if name in _QASE_USUAL else frozenset()


def qase_steps(cells: StepParts) -> list[StepParts]:
    """Each cell has a line for each step, such as `1. "Open the cart"`. The numbers join them."""
    columns = [_quoted(cell, name) for cell, name in zip(cells, _QASE_LABELS, strict=True)]
    # An empty cell means that no step has this part.
    numbers = {tuple(texts) for texts in columns if texts}
    if len(numbers) > 1:
        raise StepsProblem("The step numbers of the actions, data and results do not match.")
    return [
        StepParts(*(texts.get(number, "") for texts in columns))
        for number in next(iter(numbers), ())
    ]


_QASE_LABELS = ("steps_actions", "steps_data", "steps_result")
_QASE_NUMBER = re.compile(r"\s*([0-9]{1,4})\.[ \t]*")
_DECODER = json.JSONDecoder(strict=False)


def _quoted(cell: str, name: str) -> dict[int, str]:
    found: dict[int, str] = {}
    place, end = 0, len(cell.rstrip())
    while place < end:
        number = _QASE_NUMBER.match(cell, place)
        try:
            if number is None or cell[number.end()] != '"':
                raise ValueError
            text, place = _DECODER.raw_decode(cell, number.end())
        except ValueError, IndexError:
            raise StepsProblem(
                f"{name}: Step {len(found) + 1} is not written as a number and a text in quotes."
            ) from None
        if int(number[1]) != len(found) + 1:
            raise StepsProblem(f"{name}: Number {number[1]} does not follow {len(found)}.")
        found[int(number[1])] = text
    return found


class SuiteProblem(ValueError):
    """The suite of a case cannot be used."""


MAX_SUITE_PATH = 2000
_SUITE = "suite: "
_MARK = re.compile(r" ~[a-z2-7]{6}$")


def suite_tag(path: str) -> str:
    """The tag for a suite. It depends on nothing but the path, so it is always the same one.

    A path that is fine as it is stays. Any other, which is too long, has a comma or differs
    from its tag in capitals or spaces, gets a mark made from the whole path, such as
    `suite: …/saved card ~k3f9qa`. A path that ends like that itself gets another mark. So two
    suites get the same tag only if the marks and the rest happen to be equal, which is less
    likely than one in a billion. Within one file the reader checks that.
    """
    plain = _SUITE + path
    if (
        plain == clean_tag(plain)
        and "," not in path
        and len(plain) <= MAX_NAME
        and not _MARK.search(path)
    ):
        return plain
    mark = f" ~{_hash(path)}"
    room = MAX_NAME - len(_SUITE) - len(mark)
    text = clean_tag(path).replace(",", ";")
    if len(text) > room:
        parts = text.split("/")
        end = parts.pop().strip()
        if len(end) + 2 > room:
            text = "…" + end[1 - room :].strip()
        else:
            while parts and len(parts[-1]) + 1 + len(end) + 2 <= room:
                end = f"{parts.pop()}/{end}"
            text = f"…/{end}"
    return clean_tag(_SUITE + text + mark)


def _hash(path: str) -> str:
    return base64.b32encode(hashlib.sha256(path.encode()).digest()).decode()[:6].lower()


class Suites:
    """The suites of a Qase export, for the path to each."""

    def __init__(self, places: MappingType[str, int]) -> None:
        self._places = places
        self._found: dict[str, tuple[str, str]] = {}

    def _read(self, cells: Sequence[str]) -> list[str]:
        return [qase_value(self._places, cells, name) for name in QASE_SUITE_PARTS]

    def add(self, cells: Sequence[str]) -> None:
        name, suite_id, parent = self._read(cells)
        if suite_id and name:
            self._found.setdefault(suite_id, (name, parent))

    def path(self, cells: Sequence[str]) -> str:
        """From the outermost suite to the one of this case, such as `ui/test_cart.py`."""
        name, suite_id, parent = self._read(cells)
        if not name:
            name, parent = self._found.get(suite_id, ("", ""))
        path = [name] if name else []
        length = len(name)
        too_long = SuiteProblem(
            f"The path of the suite is longer than {MAX_SUITE_PATH:,} characters."
        )
        if length > MAX_SUITE_PATH:
            raise too_long
        seen = {suite_id}
        while parent in self._found and parent not in seen:
            seen.add(parent)
            name, parent = self._found[parent]
            path.append(name)
            length += len(name) + 1
            if length > MAX_SUITE_PATH:  # A chain of them can get longer than the whole file.
                raise too_long
        return "/".join(reversed(path))


def _qase_prefix(file_name: str) -> str:
    """From a name such as `SHOP-2026-12-31.csv`."""
    match = re.match(r"([A-Za-z][A-Za-z0-9]*-)[0-9]{4}-[0-9]{2}-[0-9]{2}", file_name)
    return match[1].upper() if match else ""


# Suggestions

_USUAL_NAMES: dict[Target, tuple[str, ...]] = {
    "key": ("key", "id", "caseid", "casekey", "testid", "testkey", "testcaseid", "testcasekey"),
    "title": ("title", "name", "summary", "casetitle", "casename", "testcase", "testcasename"),
    "preconditions": ("preconditions", "precondition", "prerequisites"),
    "priority": ("priority",),
    "kind": ("kind", "automation"),
    "status": ("status",),
    "tags": ("tags", "labels"),
    "step": ("stepnumber", "stepno", "stepnr", "stepid"),
    "action": ("action", "actions", "stepaction", "teststep", "teststeps", "step", "steps"),
    "data": ("data", "testdata", "stepdata"),
    "expected": ("expected", "expectedresult", "expectedresults", "stepresult"),
}
"""How other tools and people call a field, in small letters without spaces and signs."""


def suggest(
    layout: Layout, names: Sequence[str], file_name: str, numbers: Collection[str] = ()
) -> Mapping:
    """`numbers` are the names of the columns that seem to hold only numbers."""
    if layout == "tms":
        return Mapping(columns={name: name for name in TMS_COLUMNS})
    if layout == "qase":
        columns = {name: _QASE_COLUMNS[name] for name in names if name in _QASE_COLUMNS}
        values = Values(
            kind={"is-not-automated": "manual"},
            status={"actual": "active"},
        )
        return Mapping(columns=columns, values=values, key_prefix=_qase_prefix(file_name))
    simple = {name: re.sub(r"[\W_]", "", name.casefold()) for name in names}
    columns = {}
    for target, usual in _USUAL_NAMES.items():
        for word in usual:  # The first ones say it best.
            found = [name for name in names if simple[name] == word and name not in columns]
            if found:
                columns[found[0]] = target
                break
    if "step" not in columns.values():  # "Step" can be the action too, which had its turn.
        found = [n for n in names if simple[n] == "step" and n not in columns and n in numbers]
        columns |= {name: "step" for name in found[:1]}
    if "action" not in columns.values():
        columns = {name: t for name, t in columns.items() if t not in ("data", "expected", "step")}
    return Mapping(columns=columns)
