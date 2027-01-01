"""Turns the text of a file into test cases. Nothing here knows the database.

A problem with the whole file raises. A problem with a case is noted on that case, so that
the preview can show all of them at once.
"""

import csv
import json
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence, Set
from dataclasses import dataclass, field
from io import StringIO
from itertools import islice, pairwise
from typing import Any, get_args

from pydantic import ValidationError

from tms.core.errors import Invalid
from tms.features.case_transfer import layouts
from tms.features.case_transfer.layouts import StepParts, StepsProblem, SuiteProblem, cell_at
from tms.features.case_transfer.schemas import (
    MAX_COLUMNS,
    Column,
    ColumnUse,
    Layout,
    Listed,
    RowError,
    SuiteTag,
    Target,
    UnknownValue,
)
from tms.features.case_transfer.schemas import Mapping as ColumnMapping
from tms.features.cases.schemas import MAX_STEPS, CaseCreate, Kind, Priority, Status, Step
from tms.features.tags.schemas import MAX_TAGS_PER_CASE

MAX_CASES = 5000
MAX_TOTAL_STEPS = 50_000
"""In one file. Each takes far more memory than its text, and the host has little."""
MAX_ROWS = 1_048_576
"""As many as a sheet of Excel has."""
MAX_TAG_ENTRIES = 200
"""Far more than a case can have, in case some are there twice. More are not even looked at."""
MAX_ERRORS = 5
"""For one case. The first ones say enough."""
MAX_UNKNOWN = 50
SAMPLES = 3
SAMPLE_LENGTH = 80
SHOWN_TITLE = 200

OWN_VALUES: dict[Listed, tuple[str, ...]] = {
    "priority": get_args(Priority),
    "kind": get_args(Kind),
    "status": get_args(Status),
}
DEFAULTS: dict[Listed, str] = {"priority": "medium", "kind": "manual", "status": "draft"}
STEP_PARTS: tuple[Target, ...] = ("action", "data", "expected")
MANY_COLUMNS: tuple[Target, ...] = ("preconditions", "tag")
"""Several columns can go here. Everything else takes one."""

# The default of 128 KB is less than the steps of one long case. The size of the whole file
# is checked before this.
csv.field_size_limit(2**31 - 1)


def _shown(text: str, length: int = 500) -> str:
    """For the answer. JSON can hold signs that cannot be sent or stored."""
    return text[:length].replace("\x00", "\ufffd").encode(errors="replace").decode()


@dataclass
class FileCase:
    """A case as the file has it."""

    row: int
    key: str | None = None
    title: str = ""
    step_count: int = 0
    """In the file."""
    emptied: set[str] = field(default_factory=set)
    """The fields with a fixed list of values whose cell is empty. They go back to the default."""
    data: CaseCreate | None = None
    """None if something is wrong with it."""
    given: frozenset[str] = frozenset()
    """The fields that the file has. A case that exists keeps the others."""
    step_parts: frozenset[str] = frozenset(STEP_PARTS)
    """The parts of the steps that the file has."""
    extra_tags: list[str] = field(default_factory=list)
    """Added to the tags it has, if the file has no `tags`."""
    loses_parts: bool = False
    keeps_parts_elsewhere: bool = False
    """Test data or expected results that are now with another action."""
    notes: list[str] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    error_count: int = 0

    def add_error(self, message: str, row: int | None = None) -> None:
        self.error_count += 1
        message = _shown(message)
        if self.error_count <= MAX_ERRORS:
            self.errors.append(RowError(row=self.row if row is None else row, message=message))
        elif self.error_count == MAX_ERRORS + 1:
            self.errors.append(RowError(row=self.row, message="There are more problems."))


@dataclass
class FileContent:
    cases: list[FileCase]
    suite_rows: int = 0
    skipped_rows: int = 0
    unknown_values: list[UnknownValue] = field(default_factory=list)
    unused_columns: list[ColumnUse] = field(default_factory=list)
    suite_tags: list[SuiteTag] = field(default_factory=list)


def _not_readable(what: str, reason: str) -> Invalid:
    return Invalid(f"This file cannot be read as {what}. {reason}", field="content")


def _check_text(content: str, what: str) -> str:
    if "\x00" in content:
        raise _not_readable(what, "It is not a text file. Save an Excel file as CSV first.")
    return content.removeprefix("\ufeff")


def _too_many() -> Invalid:
    return Invalid(
        f"The file has more than {MAX_CASES:,} test cases. Split it into smaller files.",
        field="content",
    )


def _check_steps(total: int) -> None:
    if total > MAX_TOTAL_STEPS:
        raise Invalid(
            f"The file has {total:,} steps, and the limit is {MAX_TOTAL_STEPS:,}. "
            "Split it into smaller files.",
            field="content",
        )


def _steps_that_count(steps: Sequence[object]) -> int:
    """A case with too many steps is an error of its own and gets none of them."""
    return len(steps) if len(steps) <= MAX_STEPS else 0


class Table:
    """A CSV file: its columns, and its rows as often as they are needed."""

    def __init__(self, content: str) -> None:
        self._content = _check_text(content, "CSV")
        self._delimiter = self._find_delimiter()
        first = next(self._records(), None)
        if first is None:
            raise _not_readable("CSV", "It is empty.")
        headers = [header.strip() for header in first[1]]
        if len(headers) > MAX_COLUMNS:
            raise _not_readable("CSV", f"It has more than {MAX_COLUMNS} columns.")
        self.layout: Layout = layouts.find_layout(headers)
        self.names = _unique(headers)
        self.places = {name: place for place, name in enumerate(self.names)}

    def _find_delimiter(self) -> str:
        """The one that cuts the header into the most columns."""

        def columns(delimiter: str) -> int:
            try:
                return len(next(self._records(delimiter), (0, []))[1])
            except Invalid:
                return 0

        return max(",;\t", key=columns)

    def _records(self, delimiter: str | None = None) -> Iterator[tuple[int, list[str]]]:
        """Each row with its number, as a spreadsheet counts them. Empty lines count too."""
        lines = csv.reader(
            StringIO(self._content, newline=""),
            delimiter=delimiter or self._delimiter,
            strict=True,
        )
        number = 0
        while True:
            number += 1
            try:
                cells = next(lines)
            except StopIteration:
                return
            except csv.Error as exc:
                raise _not_readable(
                    "CSV", f"Look at the quotes in row {number}, near line {lines.line_num}."
                ) from exc
            if number > MAX_ROWS:
                raise _not_readable(
                    "CSV", f"It has more than {MAX_ROWS:,} rows. Remove the empty ones."
                )
            if cells:
                yield number, cells

    def rows(self) -> Iterator[tuple[int, list[str], bool]]:
        """The rows below the header, cut to its length, and whether they have more cells.

        Many can be much shorter. Whoever reads them does no work for cells that are not there.
        """
        size = len(self.names)
        for index, (number, cells) in enumerate(self._records()):
            if index == 0:
                continue
            if self.layout == "tms":
                cells = [layouts.without_guard(cell) for cell in cells]
            if len(cells) > size:
                yield number, cells[:size], any(cell.strip() for cell in cells[size:])
            else:
                yield number, cells, False

    def columns(self) -> list[Column]:
        """With the first few things that are in each."""
        samples: list[list[str]] = [[] for _ in self.names]
        for _, cells, _ in self.rows():
            for found, cell in zip(samples, cells, strict=False):
                if cell and len(found) < SAMPLES and (text := " ".join(cell[:1000].split())):
                    text = text if len(text) <= SAMPLE_LENGTH else text[: SAMPLE_LENGTH - 1] + "…"
                    if text not in found:
                        found.append(text)
        return [Column(name=n, samples=s) for n, s in zip(self.names, samples, strict=True)]


def _unique(headers: Sequence[str]) -> list[str]:
    """Names to choose from. Two columns with the same name get a number."""
    names: list[str] = []
    seen: set[str] = set()
    for place, header in enumerate(headers, 1):
        name = base = header or f"Column {place}"
        number = 1
        while name in seen:
            number += 1
            name = f"{base} ({number})"
        seen.add(name)
        names.append(name)
    return names


def check_mapping(table: Table, mapping: ColumnMapping) -> None:
    if unknown := [name for name in mapping.columns if name not in table.names]:
        raise Invalid(f"The file has no column {unknown[0][:100]}.", field="mapping.columns")
    for target, count in Counter(mapping.columns.values()).items():
        if count > 1 and target not in MANY_COLUMNS:
            raise Invalid(f"Only one column can be the {target}.", field="mapping.columns")
    targets = set(mapping.columns.values())
    if "title" not in targets:
        raise Invalid("Choose the column with the title.", field="mapping.columns")
    if targets & {"data", "expected"} and "action" not in targets:
        raise Invalid(
            "Choose the column with the action of a step too, or leave out the others.",
            field="mapping.columns",
        )
    if "suite" in targets and (
        table.layout != "qase" or mapping.columns.get(layouts.QASE_SUITE) != "suite"
    ):
        raise Invalid("Only the suite of a Qase export has a path.", field="mapping.columns")
    prefix = mapping.key_prefix
    if prefix and not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*-[A-Za-z0-9-]*", prefix):
        raise Invalid(
            "Start the prefix with a letter and use only letters, numbers and hyphens, with at "
            "least one hyphen, such as SHOP-.",
            field="mapping.key_prefix",
        )


@dataclass
class _Draft:
    """The cells of a case while its rows are read."""

    case: FileCase
    cells: list[str]
    steps: list[tuple[int, StepParts]] = field(default_factory=list)
    used: set[int] = field(default_factory=set)
    """Columns that are not imported but have content."""
    numbers: list[str] = field(default_factory=list)


class _Reader:
    def __init__(self, table: Table, mapping: ColumnMapping) -> None:
        self.table = table
        self.mapping = mapping
        self.is_qase = table.layout == "qase"
        self.places: dict[Target, list[int]] = {}
        for place, name in enumerate(table.names):
            if name in mapping.columns:
                self.places.setdefault(mapping.columns[name], []).append(place)
        used = {place for places in self.places.values() for place in places}
        if "suite" in self.places:  # The path is made of all three.
            used |= {n for n, name in enumerate(table.names) if name in layouts.QASE_SUITE_PARTS}
        self.unused = {place for place in range(len(table.names)) if place not in used}
        parts = {place for part in STEP_PARTS for place in self.places.get(part, [])}
        self.case_places = sorted(used - parts - set(self.places.get("step", [])))
        self.ignored = [
            layouts.qase_ignored(name) if self.is_qase else frozenset[str]() for name in table.names
        ]
        self.suites = layouts.Suites(table.places) if "suite" in self.places else None
        self.meanings = {name: mapping.values.of(name) for name in OWN_VALUES}
        self.values: Counter[tuple[Listed, str]] = Counter()
        self.uses: Counter[int] = Counter()
        self.suite_paths: dict[str, str] = {}
        self.suite_uses: Counter[str] = Counter()
        self.total_steps = 0

    def cell(self, cells: Sequence[str], target: Target) -> str:
        places = self.places.get(target)
        return cell_at(cells, places[0]) if places else ""

    def read(self) -> FileContent:
        if self.suites:
            # A suite can come after the cases that are in it.
            for _, cells, _ in self.table.rows():
                self.suites.add(cells)
        content = FileContent(cases=[])
        content.cases = self._finish_all(self._collect(content))
        content.unknown_values = [
            UnknownValue(
                field=name,
                value=value,
                cases=count,
                meaning=self.meanings[name].get(value),
            )
            for (name, value), count in list(self.values.items())[:MAX_UNKNOWN]
        ]
        content.unused_columns = [
            ColumnUse(name=self.table.names[place], cases=self.uses[place])
            for place in sorted(self.unused)
            if self.uses[place]
        ]
        content.suite_tags = [
            SuiteTag(path=path, tag=tag, cases=self.suite_uses[path])
            for tag, path in self.suite_paths.items()
            if tag != f"suite: {path}"
        ]
        return content

    def _finish_all(self, drafts: Iterable[_Draft]) -> list[FileCase]:
        """One by one, so that the cells of all cases are never in memory together."""
        cases: list[FileCase] = []
        for draft in drafts:
            case = self._finish(draft)
            if self.total_steps <= MAX_TOTAL_STEPS:
                cases.append(case)
            else:  # The rest is only counted, for the message.
                cases.clear()
        _check_steps(self.total_steps)
        return cases

    def _collect(self, content: FileContent) -> Iterator[_Draft]:
        """Which rows make up which case. Each comes when its last row was read."""
        last: _Draft | None = None
        count = 0
        for row, cells, has_more in self.table.rows():
            if not has_more and not any(cells):
                content.skipped_rows += 1
                continue
            key, title = self.cell(cells, "key").strip(), self.cell(cells, "title").strip()
            parts = StepParts(*(self.cell(cells, part) for part in STEP_PARTS))
            has_step = any(part.strip() for part in parts)
            if not key and not title and not has_step:
                if self.is_qase and layouts.is_suite(self.table.places, cells):
                    content.suite_rows += 1
                else:
                    content.skipped_rows += 1
                continue
            if last and not self.is_qase and self._belongs(last, key, title):
                draft = last
                self._compare(draft, row, cells)
            else:
                if last:
                    yield last
                last = draft = _Draft(FileCase(row=row), cells)
                count += 1
                if count > MAX_CASES:
                    raise _too_many()
                if not key and not title:
                    draft.case.add_error("This step has no test case above it.")
            if has_more:
                draft.case.add_error("This row has more cells than the header.", row)
            if has_step:
                draft.case.step_count += 1
                if len(draft.steps) <= MAX_STEPS:  # One more is enough to see that it is wrong.
                    draft.steps.append((row, parts))
                    draft.numbers.append(self.cell(cells, "step").strip())
            draft.used.update(
                place
                for place, cell in enumerate(cells)
                if cell
                and place in self.unused
                and (text := cell.strip())
                and text not in self.ignored[place]
            )
        if last:
            yield last

    def _belongs(self, last: _Draft, key: str, title: str) -> bool:
        if not key:
            return not title
        return key.upper() == self.cell(last.cells, "key").strip().upper()

    def _compare(self, draft: _Draft, row: int, cells: list[str]) -> None:
        """A further row of a case may repeat its fields, but not say something else."""
        for place in self.case_places:
            if place >= len(cells):
                break
            text = cells[place].strip()
            if (
                text
                and text != cell_at(draft.cells, place).strip()
                and place not in self.places.get("key", [])
            ):
                draft.case.add_error(
                    f"{self.table.names[place]} is different from the first row of this test "
                    f"case, row {draft.case.row}.",
                    row,
                )

    def _finish(self, draft: _Draft) -> FileCase:
        case, cells = draft.case, draft.cells
        self.uses.update(draft.used)
        fields: dict[str, Any] = {"title": self.cell(cells, "title")}
        case.title = " ".join(fields["title"].split())[:SHOWN_TITLE]
        if key := self.cell(cells, "key").strip():
            is_number = re.fullmatch(r"[0-9]+", key) is not None
            if is_number and self.mapping.key_prefix:
                key = self.mapping.key_prefix + key
            if is_number and not self.mapping.key_prefix:
                case.add_error(f"Key: {key[:50]} is only a number. Add a prefix, such as SHOP-.")
            else:
                fields["key"] = key
            case.key = key.upper()[:SHOWN_TITLE]
        if "preconditions" in self.places:
            fields["preconditions"] = self._preconditions(cells)
        for name in OWN_VALUES:
            if name in self.places:
                fields[name] = self._listed(case, name, self.cell(cells, name).strip())
        case.extra_tags = self._extra_tags(case, cells)
        if "tags" in self.places:
            names = dict.fromkeys(name.strip() for name in self.cell(cells, "tags").split(","))
            fields["tags"] = [*(name for name in names if name), *case.extra_tags]
        rows: list[int] = []
        if "action" in self.places:
            case.step_parts = frozenset(part for part in STEP_PARTS if part in self.places)
            try:
                steps = self._steps(draft)
            except StepsProblem as exc:
                case.add_error(str(exc))
                steps = []
            self.total_steps += _steps_that_count(steps)
            if self.total_steps > MAX_TOTAL_STEPS:
                return case
            fields["steps"] = [step._asdict() for _, step in steps]
            rows = [row for row, _ in steps]
            if case.step_count <= MAX_STEPS:
                case.step_count = len(steps)
        if self.is_qase:
            kind = layouts.qase_value(self.table.places, cells, "steps_type")
            if kind not in ("", "classic"):
                case.add_error(f"Steps of the type {kind[:50]} are not supported, only classic.")
        _check(case, fields, rows)
        if draft.numbers and not _in_order(draft.numbers):
            case.notes.append(
                "The step numbers are not in order. The order of the rows counts, not the numbers."
            )
        return case

    def _preconditions(self, cells: Sequence[str]) -> str:
        texts = []
        places = self.places["preconditions"]
        for place in places:
            name, text = self.table.names[place], cell_at(cells, place)
            if self.is_qase and layouts.is_qase_none(name, text):
                text = ""
            if len(places) == 1:
                return text
            if text.strip():
                texts.append(f"{name[:1].upper()}{name[1:]}:\n{text.strip()}")
        return "\n\n".join(texts)

    def _listed(self, case: FileCase, name: Listed, value: str) -> str:
        if not value:
            case.emptied.add(name)
            return DEFAULTS[name]
        own = value.lower()
        if own in OWN_VALUES[name]:
            return own
        self.values[name, value] += 1
        meaning = self.meanings[name].get(value)
        if meaning is None:
            case.add_error(f"The TMS has no {name} called {value[:50]}. Choose what it means.")
            return DEFAULTS[name]
        return meaning

    def _extra_tags(self, case: FileCase, cells: Sequence[str]) -> list[str]:
        tags = []
        for place in self.places.get("tag", []):
            if text := cell_at(cells, place).strip():
                tags.append(f"{self.table.names[place]}: {text}")
        if self.suites:
            try:
                if path := self.suites.path(cells):
                    tags.append(self._suite_tag(path))
            except SuiteProblem as exc:
                case.add_error(str(exc))
        return tags

    def _suite_tag(self, path: str) -> str:
        tag = layouts.suite_tag(path)
        if self.suite_paths.setdefault(tag, path) != path:  # One in a billion, but never silent.
            raise SuiteProblem(
                f"This suite would get the tag {tag} of another one. Rename one of them."
            )
        self.suite_uses[path] += 1
        return tag

    def _steps(self, draft: _Draft) -> list[tuple[int, StepParts]]:
        """Each case says for itself how its steps are written.

        With several rows, or a number in the column for it, each row is a step. Text that
        looks like a list with numbers then belongs to its step. So does all text of an export.
        """
        if not draft.steps or self.table.layout == "tms" or any(draft.numbers):
            return draft.steps
        if len(draft.steps) > 1:
            for number, (_, parts) in enumerate(draft.steps, 1):
                if layouts.has_several_numbers(parts.action):
                    draft.case.notes.append(
                        f"Step {number} has several numbered lines. They stay one step, because "
                        "this test case has more than one row with steps."
                    )
                    break
            return draft.steps
        [(row, parts)] = draft.steps
        split = layouts.qase_steps if self.is_qase else layouts.numbered_steps
        return [(row, step) for step in split(parts)]


def _in_order(numbers: list[str]) -> bool:
    given = [int(number) for number in numbers if re.fullmatch(r"[0-9]{1,9}", number)]
    return all(a < b for a, b in pairwise(given))


FIELD_LABELS = {
    "key": "Key",
    "title": "Title",
    "preconditions": "Preconditions",
    "priority": "Priority",
    "kind": "Kind",
    "status": "Status",
    "tags": "Tags",
    "steps": "Steps",
    "action": "Action",
    "data": "Test data",
    "expected": "Expected result",
}


def _check(case: FileCase, fields: Mapping[str, Any], step_rows: Sequence[int] = ()) -> None:
    """The same rules as for a case that someone writes. `step_rows` has the row of each step."""
    if "tags" not in fields and len(case.extra_tags) > MAX_TAG_ENTRIES:
        case.add_error(TOO_MANY_TAGS)
        return
    fields = _bounded(case, fields)
    case.given = frozenset(fields)
    try:
        if "tags" in fields:
            data = CaseCreate.model_validate(fields)
        else:
            data = CaseCreate.model_validate({**fields, "tags": case.extra_tags})
    except ValidationError as exc:
        for error in exc.errors(include_url=False, include_input=False):
            place = error["loc"]
            if not place:  # Half of a character in the name of a field.
                case.add_error("The name of a field cannot be read.")
                continue
            row = None
            what = FIELD_LABELS.get(str(place[0]), str(place[0])[:50])
            if place[0] == "steps" and len(place) > 1 and isinstance(place[1], int):
                row = step_rows[place[1]] if step_rows else None
                part = FIELD_LABELS.get(str(place[2]), str(place[2])[:50]) if place[2:] else what
                what = f"Step {place[1] + 1}, {part}"
            elif place[0] == "tags" and len(place) > 1 and isinstance(place[1], int):
                tags = fields.get("tags", case.extra_tags)
                what = f"Tag {str(tags[place[1]]).strip()[:80]}"
            case.add_error(f"{what}: {_message(error)}", row)
        return
    if case.error_count == 0:
        case.data = data
        case.extra_tags = [] if "tags" in fields else data.tags
        case.key = data.key


TOO_MANY_TAGS = f"Tags: Use at most {MAX_TAGS_PER_CASE} tags."
_CASE_FIELDS = CaseCreate.model_fields.keys()
_STEP_FIELDS = Step.model_fields.keys()


def _bounded(case: FileCase, fields: Mapping[str, Any]) -> Mapping[str, Any]:
    """Without what is certainly wrong and can be there a million times.

    Checking it takes hundreds of times the memory of the file, for errors nobody reads.
    """
    fields = _without_unknown(case, fields, _CASE_FIELDS, "")
    tags, steps = fields.get("tags"), fields.get("steps")
    if isinstance(tags, list) and len(tags) > MAX_TAG_ENTRIES:
        case.add_error(TOO_MANY_TAGS)
        fields = {**fields, "tags": []}
    if isinstance(steps, list):
        if len(steps) > MAX_STEPS:
            case.add_error(f"Steps: At most {MAX_STEPS:,} steps are possible.")
            steps = []
        steps = [
            _without_unknown(case, step, _STEP_FIELDS, f"Step {number}, ")
            if isinstance(step, dict)
            else step
            for number, step in enumerate(steps, 1)
        ]
        fields = {**fields, "steps": steps}
    return fields


def _without_unknown(
    case: FileCase, fields: Mapping[str, Any], known: Set[str], where: str
) -> Mapping[str, Any]:
    if fields.keys() <= known:
        return fields
    for name in islice((name for name in fields if name not in known), MAX_ERRORS + 1):
        case.add_error(f"{where}{name[:50]}: The TMS has no such field.")
    return {name: value for name, value in fields.items() if name in known}


def _message(error: Any) -> str:
    context = error.get("ctx", {})
    match error["type"]:
        case "missing":
            return "This is missing."
        case "string_too_short":
            return "This is missing." if context["min_length"] == 1 else "This is too short."
        case "string_too_long" | "too_long":
            what = "steps" if error["type"] == "too_long" else "characters"
            return f"At most {context['max_length']:,} {what} are possible."
        case "extra_forbidden":
            return "The TMS has no such field."
        case _:
            return str(error["msg"]).removeprefix("Value error, ")


def read_csv(table: Table, mapping: ColumnMapping) -> FileContent:
    check_mapping(table, mapping)
    return _Reader(table, mapping).read()


JSON_NAME, JSON_VERSION = "bbm-tms-cases", 1


def read_json(content: str) -> FileContent:
    """Only what the TMS exports itself."""
    try:
        data = json.loads(_check_text(content, "JSON"))
    except (ValueError, RecursionError) as exc:
        line = f" Look at line {exc.lineno}." if isinstance(exc, json.JSONDecodeError) else ""
        raise _not_readable("JSON", f"It is not complete or not correct.{line}") from exc
    if (
        not isinstance(data, dict)
        or data.keys() != {"format", "version", "cases"}
        or data["format"] != JSON_NAME
        or not isinstance(data["cases"], list)
    ):
        raise _not_readable("JSON", "It is not an export of the TMS. Use CSV for other tools.")
    if data["version"] != JSON_VERSION:
        raise _not_readable("JSON", "Another version of the TMS made it.")
    if len(data["cases"]) > MAX_CASES:
        raise _too_many()
    _check_steps(
        sum(
            _steps_that_count(fields["steps"])
            for fields in data["cases"]
            if isinstance(fields, dict) and isinstance(fields.get("steps"), list)
        )
    )
    cases = []
    for number, fields in enumerate(data["cases"], 1):
        case = FileCase(row=number)
        cases.append(case)
        if not isinstance(fields, dict):
            case.add_error("This is not a test case.")
            continue
        key, title, steps = (fields.get(name) for name in ("key", "title", "steps"))
        if key is None:  # Written out as null or left out, it gets an automatic one.
            fields = {name: value for name, value in fields.items() if name != "key"}
        case.key = _shown(key.strip().upper(), SHOWN_TITLE) if isinstance(key, str) else None
        case.title = _shown(" ".join(title.split()), SHOWN_TITLE) if isinstance(title, str) else ""
        case.step_count = len(steps) if isinstance(steps, list) else 0
        if isinstance(steps, list) and any(
            isinstance(step, dict) and "shared_step_id" in step for step in steps
        ):
            case.add_error("Steps: A file has the full text of the steps, not shared steps.")
            continue
        _check(case, fields)
    return FileContent(cases=cases)
