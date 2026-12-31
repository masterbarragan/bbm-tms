"""The library of shared steps.

Whoever changes a shared step holds the project and then the shared step (see
`lock_project`). Every case that uses it gets a new version with the new text in the
same transaction, so the current version of a case is never behind the library.
"""

import hashlib
import json

from sqlalchemy import (
    BigInteger,
    ColumnElement,
    Text,
    and_,
    any_,
    cast,
    delete,
    exists,
    func,
    literal_column,
    select,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from tms.access import Principal, Role, check_again, lock_project, open_project, require_user
from tms.actors import actor_names
from tms.core import audit
from tms.core.db import flush_or_conflict, stream
from tms.core.errors import Conflict, NotFound, StaleRevision
from tms.core.paging import SortKey, comes_after, read_cursor, read_text, write_cursor
from tms.core.words import ACCENTS
from tms.features.cases.models import TestCase, TestCaseVersion
from tms.features.cases.schemas import MAX_STEPS, Step
from tms.features.cases.service import (
    OF_CASE,
    StoredSteps,
    add_versions,
    all_steps,
    search_columns,
)
from tms.features.shared_steps.models import SharedStep
from tms.features.shared_steps.schemas import (
    SharedStepCreate,
    SharedStepOut,
    SharedStepPage,
    SharedStepSearch,
    SharedStepSummary,
    SharedStepUpdate,
    SharedStepUpdated,
    UsingCase,
    UsingCasePage,
)
from tms.features.shared_steps.usage import uses, with_text

NO_SHARED_STEP = "Shared step not found."
_NFKD: ColumnElement[str] = literal_column("NFKD")  # A keyword, not a text.

_CURRENT = and_(OF_CASE, TestCaseVersion.version == TestCase.current_version)

_CASE_COUNT = (
    select(func.count())
    .select_from(TestCaseVersion)
    .join(TestCase, _CURRENT)
    .where(TestCase.project_id == SharedStep.project_id, uses(SharedStep.id))
    .correlate(SharedStep)
    .scalar_subquery()
)
_WAS_USED = (
    exists()
    .where(TestCaseVersion.project_id == SharedStep.project_id, uses(SharedStep.id))
    .correlate(SharedStep)
)
_STEP_COUNT = func.jsonb_array_length(SharedStep.steps_json)


def _folded(text: object) -> ColumnElement[str]:
    """In small letters without accents, as the search for cases compares titles."""
    marks = f"[{ACCENTS[0]}-{ACCENTS[1]}]"
    bare = func.regexp_replace(func.normalize(text, _NFKD), marks, "", "g")
    return func.lower(bare, type_=Text).collate("C")


def list_shared_steps(
    session: Session, principal: Principal, project_id: int, search: SharedStepSearch
) -> SharedStepPage:
    """By name. One statement reads it all, so the total and the counts fit together."""
    open_project(session, principal, project_id)
    name = _folded(SharedStep.name)
    keys = [SortKey(name, False, read_text), SortKey(SharedStep.id, False, int)]
    words = search.q.split()
    matches = (
        select(SharedStep.id.label("shared_id"), name.label("folded"))
        .where(
            SharedStep.project_id == project_id,
            SharedStep.is_archived.is_(search.archived),
            *(func.strpos(name, _folded(word)) > 0 for word in words),
        )
        .cte("matches")
    )
    order = [matches.c.folded.collate("C"), matches.c.shared_id]
    on_page = select(matches).order_by(*order).limit(search.limit + 1)
    parts = json.dumps([project_id, words, search.archived])
    fingerprint = hashlib.sha256(parts.encode()).hexdigest()[:16]
    if search.cursor is not None:
        after = read_cursor(search.cursor, fingerprint, keys)
        on_page = on_page.where(comes_after(keys, order, after))
    page = on_page.subquery("page")
    total = select(func.count().label("total")).select_from(matches).subquery("total")
    rows = session.execute(
        # The total is there even if the page has nothing.
        select(total.c.total, SharedStep, _STEP_COUNT, _CASE_COUNT, page.c.folded)
        .select_from(total)
        .outerjoin(page, true())
        .outerjoin(SharedStep, SharedStep.id == page.c.shared_id)
        .order_by(page.c.folded.collate("C"), page.c.shared_id)
    ).all()
    found = [row for row in rows if row[1] is not None]
    shown = found[: search.limit]
    names = actor_names(session, {ref for row in shown for ref in _authors(row[1])})
    last = shown[-1] if len(found) > search.limit else None
    return SharedStepPage(
        items=[
            SharedStepSummary.model_validate(_fields(shared, names, steps, cases))
            for _, shared, steps, cases, _ in shown
        ],
        total=rows[0][0],
        next_cursor=write_cursor(fingerprint, [last[4], last[1].id]) if last else None,
    )


def get_shared_step(
    session: Session, principal: Principal, project_id: int, shared_step_id: int
) -> SharedStepOut:
    open_project(session, principal, project_id)
    return _show(session, project_id, shared_step_id)


def list_using_cases(
    session: Session,
    principal: Principal,
    project_id: int,
    shared_step_id: int,
    *,
    limit: int = 50,
    cursor: int | None = None,
) -> UsingCasePage:
    """Cases whose current version uses it, newest first. The cursor is the id of the last one."""
    open_project(session, principal, project_id)
    matches = (
        select(TestCase.id, TestCase.key_code, TestCase.title, TestCase.is_archived)
        .join(TestCaseVersion, _CURRENT)
        .where(TestCase.project_id == project_id, uses(shared_step_id))
        .cte("matches")
    )
    on_page = select(matches).order_by(matches.c.id.desc()).limit(limit + 1)
    if cursor is not None:
        on_page = on_page.where(matches.c.id < cursor)
    page = on_page.subquery("page")
    total = select(func.count()).select_from(matches).scalar_subquery()
    # The shared step is there even without cases, and without it there is no row at all.
    rows = session.execute(
        select(total, page.c.id, page.c.key_code, page.c.title, page.c.is_archived)
        .select_from(SharedStep)
        .outerjoin(page, true())
        .where(SharedStep.project_id == project_id, SharedStep.id == shared_step_id)
        .order_by(page.c.id.desc())
    ).all()
    if not rows:
        raise NotFound(NO_SHARED_STEP)
    found = [row for row in rows if row[1] is not None]
    return UsingCasePage(
        items=[
            UsingCase(key=key, title=title, is_archived=archived)
            for _, _, key, title, archived in found[:limit]
        ],
        total=rows[0][0],
        next_cursor=str(found[limit - 1][1]) if len(found) > limit else None,
    )


def create_shared_step(
    session: Session, principal: Principal, project_id: int, data: SharedStepCreate
) -> SharedStepOut:
    lock_project(session, principal, project_id, Role.QA_ENGINEER)
    shared = SharedStep(
        project_id=project_id,
        name=data.name,
        steps_json=[step.model_dump() for step in data.steps],
        is_archived=False,
        revision=1,
        created_by_ref=principal.actor_ref,
        updated_by_ref=principal.actor_ref,
    )
    session.add(shared)
    _flush_name(session, data.name)
    _record(session, principal, shared, "shared_step.create")
    return _show(session, project_id, shared.id)


def update_shared_step(
    session: Session,
    principal: Principal,
    project_id: int,
    shared_step_id: int,
    data: SharedStepUpdate,
) -> SharedStepUpdated:
    """Other steps make a new version of every case that uses it, or of none if one is refused.

    The name is a label and not part of the instructions, so a new name makes no versions.
    """
    shared = _lock(session, principal, project_id, shared_step_id, Role.QA_ENGINEER)
    if shared.is_archived:
        raise Conflict("This shared step is archived. Restore it before you change it.")
    if data.revision != shared.revision:
        name = actor_names(session, {shared.updated_by_ref})[shared.updated_by_ref]
        raise StaleRevision(
            f"{name} changed this shared step, and it is now at revision {shared.revision}. "
            "Read it again before you send your change with that revision."
        )
    changes: dict[str, object] = {}
    if data.name is not None and data.name != shared.name:
        changes["name"] = {"from": shared.name, "to": data.name}
        shared.name = data.name
        _flush_name(session, data.name)
    updated_cases = 0
    steps = None if data.steps is None else [step.model_dump() for step in data.steps]
    if steps is not None and steps != shared.steps_json:
        shared.steps_json = steps
        updated_cases = _update_cases(session, principal, shared, steps)
        changes |= {"content": ["steps"], "updated_cases": updated_cases}
    if changes:
        _touch(session, principal, shared)
        _record(session, principal, shared, "shared_step.update", **changes)
    shown = _show(session, project_id, shared.id)
    return SharedStepUpdated(**dict(shown), updated_cases=updated_cases)


def _update_cases(
    session: Session, principal: Principal, shared: SharedStep, steps: StoredSteps
) -> int:
    """Archived cases too, so that restoring one never brings back old text."""
    # Two statements on purpose. A case that is being saved at this moment has another
    # current version once its lock is free, and only a new statement sees that. So first
    # lock every case that ever used it, then look at what each one says now. No other case
    # can start to use it: saving one has to wait for the shared step.
    locked = session.scalars(
        select(TestCase.id)
        .where(
            TestCase.project_id == shared.project_id,
            TestCase.id.in_(
                select(TestCaseVersion.test_case_id).where(
                    TestCaseVersion.project_id == shared.project_id, uses(shared.id)
                )
            ),
        )
        .order_by(TestCase.id)
        .with_for_update(of=TestCase)
    ).all()
    check_again(session, principal, shared.project_id, Role.QA_ENGINEER)
    new_steps = with_text(shared.id, steps)
    current = (
        select(
            TestCase.id,
            TestCase.key_code,
            TestCase.current_version,
            TestCaseVersion.preconditions,
            new_steps,
        )
        .join(TestCaseVersion, _CURRENT)
        .where(
            TestCase.project_id == shared.project_id,
            TestCase.id == any_(cast(locked, ARRAY(BigInteger))),
            uses(shared.id),
        )
        .order_by(TestCase.id)
    )
    bodies: dict[int, str] = {}
    log: dict[int, dict[str, object]] = {}
    too_long: list[str] = []
    # The steps of all cases together can be more than the server has memory for.
    with stream(session, current) as rows:
        for case_id, key, version, preconditions, new in rows:
            every = all_steps(new)
            if len(every) > MAX_STEPS:
                too_long.append(key)
            bodies[case_id] = search_columns("", preconditions, every)["search_body"]
            log[case_id] = {
                "key": key,
                "version": {"from": version, "to": version + 1},
                "content": ["steps"],
                "shared_step": {"id": shared.id, "name": shared.name},
            }
    if too_long:
        more = f" and {len(too_long) - 10} more" if len(too_long) > 10 else ""
        raise Conflict(
            f"With these steps, {', '.join(too_long[:10])}{more} would have more than "
            f"{MAX_STEPS} steps. Nothing was saved.",
            field="steps",
        )
    if bodies:
        add_versions(session, principal, shared.project_id, new_steps, bodies)
        audit.record_many(
            session,
            actor_ref=principal.actor_ref,
            project_id=shared.project_id,
            action="test_case.update",
            entity_type="test_case",
            changes=log,
        )
    return len(bodies)


def set_archived(
    session: Session,
    principal: Principal,
    project_id: int,
    shared_step_id: int,
    *,
    archived: bool,
) -> SharedStepOut:
    """Cases that use it stay as they are. Doing it again changes nothing."""
    shared = _lock(session, principal, project_id, shared_step_id, Role.QA_ENGINEER)
    if shared.is_archived != archived:
        shared.is_archived = archived
        _touch(session, principal, shared)
        action = "shared_step.archive" if archived else "shared_step.restore"
        _record(session, principal, shared, action)
    return _show(session, project_id, shared.id)


def delete_shared_step(
    session: Session, principal: Principal, project_id: int, shared_step_id: int
) -> None:
    """For one that no case ever used. An old version of a case still shows its name."""
    lock_project(session, principal, project_id, Role.QA_LEAD)
    require_user(principal)
    shared = _lock(session, principal, project_id, shared_step_id, Role.QA_LEAD)
    if session.scalar(select(_WAS_USED).where(SharedStep.id == shared.id)):
        raise Conflict(
            "Test cases use this shared step, or an earlier version of one does, so it cannot be "
            "deleted. Archive it instead."
        )
    _record(session, principal, shared, "shared_step.delete")
    session.execute(
        delete(SharedStep).where(SharedStep.project_id == project_id, SharedStep.id == shared.id)
    )


def _lock(
    session: Session, principal: Principal, project_id: int, shared_step_id: int, needed: Role
) -> SharedStep:
    lock_project(session, principal, project_id, needed)
    shared = session.scalar(
        select(SharedStep)
        .where(SharedStep.project_id == project_id, SharedStep.id == shared_step_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    check_again(session, principal, project_id, needed)
    if shared is None:
        raise NotFound(NO_SHARED_STEP)
    return shared


def _show(session: Session, project_id: int, shared_step_id: int) -> SharedStepOut:
    row = session.execute(
        select(SharedStep, _CASE_COUNT, _WAS_USED).where(
            SharedStep.project_id == project_id, SharedStep.id == shared_step_id
        )
    ).one_or_none()
    if row is None:
        raise NotFound(NO_SHARED_STEP)
    shared, cases, was_used = row
    names = actor_names(session, _authors(shared))
    return SharedStepOut.model_validate(
        _fields(shared, names, len(shared.steps_json), cases)
        # Stored steps were checked when they were saved. Later rules must not hide them.
        | {"steps": [Step.model_construct(**step) for step in shared.steps_json]}
        | {"was_used": was_used}
    )


def _authors(shared: SharedStep) -> set[str]:
    return {shared.created_by_ref, shared.updated_by_ref}


def _fields(
    shared: SharedStep, names: dict[str, str], step_count: int, case_count: int
) -> dict[str, object]:
    return {
        "id": shared.id,
        "name": shared.name,
        "step_count": step_count,
        "case_count": case_count,
        "is_archived": shared.is_archived,
        "revision": shared.revision,
        "created_by": names[shared.created_by_ref],
        "created_at": shared.created_at,
        "updated_by": names[shared.updated_by_ref],
        "updated_at": shared.updated_at,
    }


def _flush_name(session: Session, name: str) -> None:
    flush_or_conflict(
        session,
        "uq_shared_steps_project_id_name",
        f"This project already has a shared step called {name}. It may be archived.",
        field="name",
    )


def _touch(session: Session, principal: Principal, shared: SharedStep) -> None:
    shared.revision += 1
    shared.updated_by_ref = principal.actor_ref
    shared.updated_at = func.now()
    session.flush()


def _record(
    session: Session, principal: Principal, shared: SharedStep, action: str, **changes: object
) -> None:
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=shared.project_id,
        action=action,
        entity_type="shared_step",
        entity_id=shared.id,
        changes={"name": shared.name, **changes},
    )
