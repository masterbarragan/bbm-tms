"""What an import would do. The preview and the import itself both ask this, so that one
never promises what the other does not do."""

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Text, any_, cast, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from tms.core.db import stream
from tms.features.case_transfer.reading import FileCase, FileContent
from tms.features.case_transfer.schemas import CasePlan, Counts, Outcome
from tms.features.cases.models import TestCase, TestCaseVersion
from tms.features.cases.schemas import CaseCreate, Step
from tms.features.cases.service import (
    CONTENT_FIELDS,
    DETAIL_FIELDS,
    OF_CASE,
    CaseChange,
    ManyChanged,
    StoredSteps,
    all_steps,
    change_log,
    search_columns,
)
from tms.features.tags.schemas import MAX_TAGS_PER_CASE
from tms.features.tags.service import CASE_TAGS

FIELDS = (*CONTENT_FIELDS, *DETAIL_FIELDS, "tags")


@dataclass
class Plan:
    cases: list[CasePlan]
    counts: Counts
    warnings: list[str]
    without_key: int = 0
    """New cases that get an automatic key."""
    new: list[CaseCreate] = field(default_factory=list)
    changes: dict[int, CaseChange] = field(default_factory=dict)
    """By the id of the case."""
    digest: str = ""
    """Changes with anything that this plan does or that it starts from."""


@dataclass
class _Planned:
    """What was found out about one case of the file."""

    outcome: Outcome
    changes: list[str] = field(default_factory=list)
    before: str = ""
    """A hash of what the changed fields hold now."""
    loses_approval: bool = False
    loses_link: bool = False
    steps: int | None = None
    """How many a case that exists has after the import."""


def make_plan(session: Session, project_id: int, content: FileContent) -> Plan:
    """The caller checked the role. To act on the plan, it also holds the project and the cases."""
    _refuse_repeated_keys(content.cases)
    plan = Plan(cases=[], counts=Counts(), warnings=[])
    waiting = {case.key: case for case in content.cases if case.key and not case.errors}
    planned = _compare_all(session, project_id, waiting, plan)
    approvals = links = losing = elsewhere = 0
    for case in content.cases:
        found = planned.get(case.key or "") if not case.errors else _Planned("error")
        if found is None:
            found = _Planned("new")
            if case.data is None:
                raise RuntimeError(f"Row {case.row} has neither data nor an error")
            plan.new.append(case.data)
        if found.outcome == "new" and case.key is None:
            plan.without_key += 1
        if found.loses_approval:
            approvals += 1
            case.notes.append("It is approved now and will need a new review.")
        if found.loses_link:
            links += 1
            case.notes.append("Its steps differ, so it loses its link to the shared steps.")
        if found.outcome == "changed":
            losing += case.loses_parts
            elsewhere += case.keeps_parts_elsewhere
        plan.cases.append(
            CasePlan(
                row=case.row,
                key=case.key,
                title=case.title,
                steps=case.step_count if found.steps is None else found.steps,
                outcome=found.outcome,
                changes=found.changes,
                notes=case.notes,
                errors=case.errors,
            )
        )
    outcomes = Counter[str](item.outcome for item in plan.cases)
    plan.counts = Counts(**outcomes)
    plan.warnings = _warnings(approvals, links, losing, elsewhere)
    # Without the number of steps: those in the file are in it, and others are not touched.
    parts = [
        [
            item.model_dump(mode="json", exclude={"steps"}),
            planned[item.key].before if item.key in planned else "",
        ]
        for item in plan.cases
    ]
    plan.digest = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
    return plan


def _warnings(approvals: int, links: int, losing: int, elsewhere: int) -> list[str]:
    warnings = []
    if approvals:
        what = "approved case" if approvals == 1 else "approved cases"
        warnings.append(f"{approvals:,} {what} will need a new review.")
    if links:
        what = "case loses its" if links == 1 else "cases lose their"
        warnings.append(
            f"{links:,} {what} link to shared steps, because the steps in the file differ."
        )
    if losing:
        what = "case loses" if losing == 1 else "cases lose"
        warnings.append(
            f"{losing:,} {what} test data or expected results, which the file has no column for."
        )
    if elsewhere:
        what = "case keeps" if elsewhere == 1 else "cases keep"
        warnings.append(
            f"{elsewhere:,} {what} old test data or expected results with another action. "
            f"Check that they fit."
        )
    return warnings


def _refuse_repeated_keys(cases: Sequence[FileCase]) -> None:
    rows: defaultdict[str, list[int]] = defaultdict(list)
    for case in cases:
        if case.key:
            rows[case.key].append(case.row)
    for case in cases:
        if case.key and len(rows[case.key]) > 1:
            others = [row for row in rows[case.key] if row != case.row]
            more = f" and {len(others) - 5} more" if len(others) > 5 else ""
            where = ", ".join(str(row) for row in others[:5]) + more
            case.add_error(f"The key {case.key} is also used in row {where}.")


def _compare_all(
    session: Session, project_id: int, cases: dict[str, FileCase], plan: Plan
) -> dict[str, _Planned]:
    """Compare the cases of the file, by key, with those that exist."""
    current = (
        select(
            TestCase.id,
            TestCase.key_code,
            TestCase.title,
            TestCase.priority,
            TestCase.kind,
            TestCase.status,
            TestCase.is_archived,
            TestCase.current_version,
            TestCase.review_status,
            CASE_TAGS,
            TestCaseVersion.preconditions,
            TestCaseVersion.steps_json,
        )
        .join(
            TestCaseVersion,
            OF_CASE & (TestCaseVersion.version == TestCase.current_version),
        )
        .where(
            TestCase.project_id == project_id,
            TestCase.key_code == any_(cast(list(cases), ARRAY(Text))),
        )
        .order_by(TestCase.id)
    )
    planned: dict[str, _Planned] = {}
    # All of the cases with their steps can be more than the server has memory for.
    with stream(session, current) as rows:
        for row in rows:
            case_id, key, title, priority, kind, status, archived, version, review = row[:9]
            case = cases[key]
            if archived:
                case.add_error(f"{key} is archived. Restore it first.")
                planned[key] = _Planned("error")
                continue
            before = {
                "title": title,
                "preconditions": row[10],
                "steps": row[11],
                "priority": priority,
                "kind": kind,
                "status": status,
                "tags": row[9],
            }
            planned[key] = _compare(case, before, case_id, version, review == "approved", plan)
    return planned


def _compare(
    case: FileCase,
    before: dict[str, Any],
    case_id: int,
    version: int,
    is_approved: bool,
    plan: Plan,
) -> _Planned:
    after = _after(case, before)
    if len(after["tags"]) > MAX_TAGS_PER_CASE:
        case.add_error(
            f"Tags: It would have {len(after['tags'])}. At most {MAX_TAGS_PER_CASE} are possible."
        )
    if case.errors:
        return _Planned("error")
    names = [name for name in FIELDS if after[name] != before[name]]
    if not names:
        return _Planned("unchanged", steps=len(all_steps(after["steps"])))
    case.notes.extend(_removed(case, before, after))
    changed = ManyChanged(**{name: after[name] for name in names})  # type: ignore[typeddict-item]
    has_content = any(name in names for name in CONTENT_FIELDS)
    search: dict[str, str] = {}
    if has_content:
        # The body can be long, so only what changes is held.
        new = search_columns(after["title"], after["preconditions"], all_steps(after["steps"]))
        body_changes = "preconditions" in names or "steps" in names
        search = {k: v for k, v in new.items() if k == "search_title" or body_changes}
    plan.changes[case_id] = CaseChange(
        key=case.key or "",
        changed=changed,
        tags_before=before["tags"],
        search=search,
        log=change_log(before, dict(changed), version),
    )
    old = json.dumps([before[name] for name in names])
    return _Planned(
        "changed",
        changes=names,
        before=hashlib.sha256(old.encode()).hexdigest(),
        steps=len(all_steps(after["steps"])),
        loses_approval=has_content and is_approved,
        loses_link="steps" in names and any("shared_step_id" in entry for entry in before["steps"]),
    )


def _removed(case: FileCase, before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """What the case has now and will not have any more."""
    notes = []
    if before["preconditions"].strip() and not after["preconditions"].strip():
        notes.append("Its preconditions will be empty.")
    steps, left = len(all_steps(before["steps"])), len(all_steps(after["steps"]))
    if left < steps:
        notes.append(f"It has {steps} {'step' if steps == 1 else 'steps'} now and {left} after.")
    for name in DETAIL_FIELDS:
        if name in case.emptied and after[name] != before[name]:
            notes.append(f"Its {name} is empty in the file: {before[name]} becomes {after[name]}.")
    if gone := sorted({*before["tags"]} - {*after["tags"]}):
        more = f" and {len(gone) - 10} more" if len(gone) > 10 else ""
        what = "tag" if len(gone) == 1 else "tags"
        notes.append(f"It loses the {what} {', '.join(gone[:10])}{more}.")
    return notes


def _after(case: FileCase, before: dict[str, Any]) -> dict[str, Any]:
    """What the case will hold. Fields that the file does not have stay as they are."""
    data = case.data
    if data is None:
        raise RuntimeError(f"Row {case.row} has neither data nor an error")
    after = dict(before)
    for name in ("title", "preconditions", *DETAIL_FIELDS, "tags"):
        if name in case.given:
            after[name] = getattr(data, name)
    if "tags" not in case.given:
        after["tags"] = sorted({*before["tags"], *case.extra_tags})
    if "steps" in case.given:
        now = [step.model_dump() for step in all_steps(before["steps"])]
        steps = _with_kept_parts(case, now)
        if steps != now:  # The same text keeps its link to the shared steps.
            after["steps"] = steps
    return after


def _with_kept_parts(case: FileCase, now: StoredSteps) -> StoredSteps:
    """The steps of the file. Parts without a column keep what they say now.

    What belongs to no step any more, or to one with another action, is named.
    """
    if case.data is None:
        return now
    steps = [step.model_dump() for step in case.data.steps if isinstance(step, Step)]
    missing = {"data", "expected"} - case.step_parts
    if not missing:
        return steps
    partners = _partners([step["action"] for step in steps], [step["action"] for step in now])
    for place, old in partners.items():
        steps[place] |= {part: now[old][part] for part in missing}
    kept = set(partners.values())
    for part, label in (("data", "test data"), ("expected", "expected result")):
        if part not in missing:
            continue
        reworded = [
            place + 1
            for place, old in sorted(partners.items())
            if now[old][part] and now[old]["action"] != steps[place]["action"]
        ]
        lost = sum(1 for old, step in enumerate(now) if step[part] and old not in kept)
        case.keeps_parts_elsewhere |= bool(reworded)
        case.loses_parts |= lost > 0
        if reworded or lost:
            case.notes.append(f"The file has no column for {label}.")
        if reworded:
            which = ", ".join(str(number) for number in reworded[:10])
            more = f" and {len(reworded) - 10} more" if len(reworded) > 10 else ""
            case.notes.append(
                f"Step {which} has another action now and keeps the old {label}. "
                "Check that it fits."
                if len(reworded) == 1
                else f"Steps {which}{more} have other actions now and keep the old {label}. "
                "Check that they fit."
            )
        if lost:
            case.notes.append(
                f"{lost} removed or changed "
                f"{'step loses its' if lost == 1 else 'steps lose their'} {label}."
            )
    return steps


def _partners(new: Sequence[str], old: Sequence[str]) -> dict[int, int]:
    """Which old step each new one continues, by their actions.

    The same action comes first: in the same order as far as possible, then moved ones. What
    is then left between two steps in order was reworded, if it is the same number of steps.
    """
    in_order = _in_same_order(new, old)
    partners = dict(in_order)
    taken = set(partners.values())
    places: defaultdict[str, list[int]] = defaultdict(list)
    for place in range(len(old) - 1, -1, -1):
        if place not in taken:
            places[old[place]].append(place)
    for place, action in enumerate(new):
        if place not in partners and places[action]:
            partners[place] = places[action].pop()
    taken = set(partners.values())
    start_new = start_old = 0
    for end_new, end_old in [*in_order, (len(new), len(old))]:
        left_new = [n for n in range(start_new, end_new) if n not in partners]
        left_old = [n for n in range(start_old, end_old) if n not in taken]
        if len(left_new) == len(left_old):
            partners.update(zip(left_new, left_old, strict=True))
        start_new, start_old = end_new + 1, end_old + 1
    return partners


def _in_same_order(new: Sequence[str], old: Sequence[str]) -> list[tuple[int, int]]:
    """The longest common subsequence. Of the same actions, the first ones."""
    start = 0
    while start < min(len(new), len(old)) and new[start] == old[start]:
        start += 1
    pairs = [(n, n) for n in range(start)]
    a, b = new[start:], old[start:]
    if not {*a} & {*b}:
        return pairs
    lengths = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) - 1, -1, -1):
        row, below = lengths[i], lengths[i + 1]
        for j in range(len(b) - 1, -1, -1):
            if a[i] == b[j]:
                row[j] = below[j + 1] + 1
            else:
                row[j] = below[j] if below[j] > row[j + 1] else row[j + 1]
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            pairs.append((start + i, start + j))
            i, j = i + 1, j + 1
        elif lengths[i + 1][j] >= lengths[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs
