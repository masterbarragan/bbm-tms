from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy import (
    BigInteger,
    ColumnElement,
    Text,
    and_,
    case,
    cast,
    column,
    delete,
    func,
    literal,
    select,
    union_all,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.orm import Session, aliased

from tms.access import Principal, Role, check_again, lock_project, open_project, require_user
from tms.actors import actor_names
from tms.core import audit
from tms.core.db import flush_or_conflict
from tms.core.errors import CaseNotFound, Conflict, NotFound, StaleRevision
from tms.core.words import plain_words
from tms.features.cases.models import DeletedCaseKey, TestCase, TestCaseVersion
from tms.features.cases.schemas import (
    MAX_STEPS,
    CaseCreate,
    CaseOut,
    CaseReview,
    CaseSummary,
    CaseUpdate,
    SharedStepInCase,
    SharedStepUse,
    Step,
    VersionOut,
    VersionSummary,
)
from tms.features.projects.models import Project
from tms.features.reviews.models import TestCaseReview
from tms.features.shared_steps.models import SharedStep
from tms.features.shared_steps.usage import SHARED_NAMES, hold_shared_steps
from tms.features.tags.models import TestCaseTag
from tms.features.tags.service import CASE_TAGS, write_tags

CONTENT_FIELDS = ("title", "preconditions", "steps")
DETAIL_FIELDS = ("priority", "kind", "status")

MAX_SEARCH_BODY = 100_000
"""PostgreSQL limits the size of a tsvector to 1 MB."""

NO_CASE = "Test case not found."

StoredSteps = list[dict[str, Any]]
"""What `steps_json` holds: single steps, and shared steps as an id with a copy of their steps."""

OF_CASE = and_(
    TestCaseVersion.project_id == TestCase.project_id, TestCaseVersion.test_case_id == TestCase.id
)

_ApprovedVersion = aliased(TestCaseVersion)
_APPROVED_TEXT_BY = (
    select(_ApprovedVersion.created_by_ref)
    .where(
        _ApprovedVersion.project_id == TestCase.project_id,
        _ApprovedVersion.test_case_id == TestCase.id,
        _ApprovedVersion.version == TestCase.reviewed_version,
    )
    .correlate(TestCase)
    .scalar_subquery()
)
"""Who saved the version that was approved last."""
_HAS_REVIEWS = (
    select(TestCaseReview.id)
    .where(
        TestCaseReview.project_id == TestCase.project_id,
        TestCaseReview.test_case_id == TestCase.id,
    )
    .correlate(TestCase)
    .exists()
)
"""Whether anything ever happened in a review, also a comment."""

# Reads take no locks, and each statement sees what is saved at its own moment.
# So what has to fit together in one answer is read with one statement.


def get_case(session: Session, principal: Principal, project_id: int, key: str) -> CaseOut:
    open_project(session, principal, project_id)
    return _full(session, *_read(session, project_id, key))


def list_versions(
    session: Session, principal: Principal, project_id: int, key: str
) -> list[VersionSummary]:
    open_project(session, principal, project_id)
    rows = session.execute(
        select(
            TestCaseVersion.version,
            TestCaseVersion.title,
            TestCaseVersion.created_by_ref,
            TestCaseVersion.created_at,
        )
        .join(TestCase, OF_CASE)
        .where(TestCase.project_id == project_id, TestCase.key_code == key.upper())
        .order_by(TestCaseVersion.version.desc())
    ).all()
    if not rows:  # Every case has at least one version.
        raise CaseNotFound(NO_CASE)
    names = actor_names(session, {row.created_by_ref for row in rows})
    return [
        VersionSummary(
            version=row.version,
            title=row.title,
            created_by=names[row.created_by_ref],
            created_at=row.created_at,
        )
        for row in rows
    ]


def get_version(
    session: Session, principal: Principal, project_id: int, key: str, version: int
) -> VersionOut:
    open_project(session, principal, project_id)
    _, stored, _, shared_names, _, _ = _read(session, project_id, key, version)
    if stored is None:
        raise NotFound("This test case has no such version.")
    return VersionOut(
        version=stored.version,
        title=stored.title,
        created_by=actor_names(session, {stored.created_by_ref})[stored.created_by_ref],
        created_at=stored.created_at,
        preconditions=stored.preconditions,
        steps=_steps(stored, shared_names),
    )


def create_case(
    session: Session, principal: Principal, project_id: int, data: CaseCreate
) -> CaseOut:
    project = lock_project(session, principal, project_id, Role.QA_ENGINEER).project
    steps = _fill_in(data.steps, hold_shared_steps(session, principal, project_id, _shared(data)))
    key = data.key or _next_key(session, project)
    old = session.get(DeletedCaseKey, (project_id, key))
    case = TestCase(
        project_id=project_id,
        key_code=key,
        title=data.title,
        priority=data.priority,
        kind=data.kind,
        status=data.status,
        is_archived=False,
        current_version=1,
        # Someone may still have the deleted case with this key open.
        revision=old.last_revision + 1 if old else 1,
        created_by_ref=principal.actor_ref,
        updated_by_ref=principal.actor_ref,
        **search_columns(data.title, data.preconditions, all_steps(steps)),
    )
    session.add(case)
    flush_or_conflict(
        session,
        "uq_test_cases_project_id_key_code",
        f"This project already has a test case with the key {case.key_code}.",
        field="key",
    )
    _add_version(session, principal, case, data.preconditions, steps)
    if data.tags:
        write_tags(session, principal, project_id, {case.id: ([], data.tags)})
    record_change(
        session,
        principal,
        case,
        "test_case.create",
        title=case.title,
        priority=case.priority,
        kind=case.kind,
        status=case.status,
        **({"tags": data.tags} if data.tags else {}),
    )
    return show_case(session, case)


def _next_key(session: Session, project: Project) -> str:
    """The next free TC number, passing over keys in use and keys of deleted cases.

    Someone may have typed a high number and deleted that case. The counter does
    not have to jump there, because deleted keys are remembered one by one.
    """
    while True:
        first = project.last_case_number + 1
        numbers = {f"TC-{number}": number for number in range(first, first + 100)}
        used = set(
            session.scalars(
                union_all(
                    select(TestCase.key_code).where(
                        TestCase.project_id == project.id, TestCase.key_code.in_(numbers)
                    ),
                    select(DeletedCaseKey.key_code).where(
                        DeletedCaseKey.project_id == project.id,
                        DeletedCaseKey.key_code.in_(numbers),
                    ),
                )
            )
        )
        for key, number in numbers.items():
            project.last_case_number = number
            if key not in used:
                return key


def update_case(
    session: Session, principal: Principal, project_id: int, key: str, data: CaseUpdate
) -> CaseOut:
    if data.tags is not None:
        lock_project(session, principal, project_id, Role.QA_ENGINEER)
    shared = hold_shared_steps(session, principal, project_id, _shared(data))
    case = lock_case(session, principal, project_id, key)
    if case.is_archived:
        raise Conflict("This test case is archived. Restore it before you change it.")
    if data.revision != case.revision:
        name = actor_names(session, {case.updated_by_ref})[case.updated_by_ref]
        raise StaleRevision(
            f"{name} changed this test case, and it is now at revision {case.revision}. "
            "Read it again before you send your change with that revision."
        )
    current = _version(session, case, case.current_version)
    if current is None:
        raise RuntimeError(f"Test case {case.id} has no version {case.current_version}")

    before = {
        "title": case.title,
        "preconditions": current.preconditions,
        "steps": current.steps_json,
        **{name: getattr(case, name) for name in DETAIL_FIELDS},
        "tags": _tags(session, case),
    }
    given = {name: getattr(data, name) for name in data.model_fields_set - {"revision"}}
    if data.steps is not None:
        given["steps"] = _fill_in(data.steps, shared, current.steps_json)
    changed = {name: value for name, value in given.items() if value != before[name]}
    if not changed:
        return show_case(session, case)

    # The versions hold the full text, so the log only says what kind of change it was.
    changes: dict[str, object] = {
        name: {"from": before[name], "to": changed[name]}
        for name in ("title", *DETAIL_FIELDS, "tags")
        if name in changed
    }
    for name in DETAIL_FIELDS:
        if name in changed:
            setattr(case, name, changed[name])
    if "tags" in changed:
        write_tags(session, principal, project_id, {case.id: (before["tags"], changed["tags"])})
    if any(name in changed for name in CONTENT_FIELDS):
        after = before | changed
        case.title = after["title"]
        case.current_version += 1
        for name, text in search_columns(
            after["title"], after["preconditions"], all_steps(after["steps"])
        ).items():
            setattr(case, name, text)
        _add_version(session, principal, case, after["preconditions"], after["steps"])
        changes["version"] = {"from": current.version, "to": case.current_version}
        changes["content"] = [name for name in CONTENT_FIELDS if name in changed]
    _touch(session, principal, case)
    record_change(session, principal, case, "test_case.update", **changes)
    return show_case(session, case)


def archive_case(session: Session, principal: Principal, project_id: int, key: str) -> CaseOut:
    return _set_archived(session, principal, project_id, key, archived=True)


def restore_case(session: Session, principal: Principal, project_id: int, key: str) -> CaseOut:
    return _set_archived(session, principal, project_id, key, archived=False)


def _set_archived(
    session: Session, principal: Principal, project_id: int, key: str, *, archived: bool
) -> CaseOut:
    """Doing it again changes nothing."""
    case = lock_case(session, principal, project_id, key)
    if case.is_archived != archived:
        case.is_archived = archived
        _touch(session, principal, case)
        action = "test_case.archive" if archived else "test_case.restore"
        record_change(session, principal, case, action)
    return show_case(session, case)


def delete_case(session: Session, principal: Principal, project_id: int, key: str) -> None:
    """For a case created by mistake. Anything with a history is archived instead."""
    lock_project(session, principal, project_id, Role.QA_LEAD)
    require_user(principal)
    case = lock_case(session, principal, project_id, key, Role.QA_LEAD)
    if case.current_version > 1:
        raise Conflict(
            f"{case.key_code} has earlier versions and cannot be deleted. Archive it instead."
        )
    # Whoever adds a review locks the case too, so none can come after this.
    if session.scalar(select(_HAS_REVIEWS).where(TestCase.id == case.id)):
        raise Conflict(
            f"{case.key_code} has a review history, which is never deleted. Archive it instead."
        )
    deleted = {"last_revision": case.revision}
    session.execute(
        insert(DeletedCaseKey)
        .values(project_id=project_id, key_code=case.key_code, **deleted)
        .on_conflict_do_update(constraint="pk_deleted_test_case_keys", set_=deleted)
    )
    # Nothing else tells afterwards which tags it had.
    tags = _tags(session, case)
    record_change(
        session,
        principal,
        case,
        "test_case.delete",
        title=case.title,
        **({"tags": tags} if tags else {}),
    )
    session.execute(
        delete(TestCaseTag).where(
            TestCaseTag.project_id == project_id, TestCaseTag.test_case_id == case.id
        )
    )
    session.execute(
        delete(TestCaseVersion).where(
            TestCaseVersion.project_id == project_id, TestCaseVersion.test_case_id == case.id
        )
    )
    session.delete(case)
    session.flush()


def _read(
    session: Session, project_id: int, key: str, version: int | None = None
) -> tuple[TestCase, TestCaseVersion | None, list[str], dict[str, str], str | None, bool]:
    """The case with its current or the given version, its tags, the names of the shared
    steps in that version, the author of the approved one and whether it has reviews, all
    from the same moment."""
    wanted = TestCaseVersion.version == (TestCase.current_version if version is None else version)
    row = session.execute(
        select(TestCase, TestCaseVersion, CASE_TAGS, SHARED_NAMES, _APPROVED_TEXT_BY, _HAS_REVIEWS)
        .outerjoin(TestCaseVersion, and_(OF_CASE, wanted))
        .where(TestCase.project_id == project_id, TestCase.key_code == key.upper())
    ).one_or_none()
    if row is None:
        raise CaseNotFound(NO_CASE)
    return row[0], row[1], row[2], row[3] or {}, row[4], row[5]


def lock_case(
    session: Session,
    principal: Principal,
    project_id: int,
    key: str,
    needed: Role = Role.QA_ENGINEER,
) -> TestCase:
    """Changes to one case take turns, and each sees what the last one saved."""
    open_project(session, principal, project_id, needed)
    case = session.scalar(
        select(TestCase)
        .where(TestCase.project_id == project_id, TestCase.key_code == key.upper())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    check_again(session, principal, project_id, needed)
    if case is None:
        raise CaseNotFound(NO_CASE)
    return case


def _version(session: Session, case: TestCase, version: int) -> TestCaseVersion | None:
    return session.scalar(
        select(TestCaseVersion).where(
            TestCaseVersion.project_id == case.project_id,
            TestCaseVersion.test_case_id == case.id,
            TestCaseVersion.version == version,
        )
    )


def _tags(session: Session, case: TestCase) -> list[str]:
    return session.scalars(select(CASE_TAGS).where(TestCase.id == case.id)).one()


def _shared(data: CaseCreate | CaseUpdate) -> list[int]:
    return [step.shared_step_id for step in data.steps or [] if isinstance(step, SharedStepUse)]


def _fill_in(
    given: Iterable[Step | SharedStepUse],
    shared: Mapping[int, SharedStep],
    before: StoredSteps | None = None,
) -> StoredSteps:
    """The steps to store, with the text of the shared steps that the caller holds.

    An archived one may only stay where it was: `before` has the steps until now.
    """
    left = Counter(step.get("shared_step_id") for step in before or [])
    result: StoredSteps = []
    for index, step in enumerate(given):
        if not isinstance(step, SharedStepUse):
            result.append(step.model_dump())
            continue
        field = f"steps.{index}.shared_step_id"
        found = shared.get(step.shared_step_id)
        if found is None:
            raise NotFound("Shared step not found.", field=field)
        left[found.id] -= 1
        if found.is_archived and left[found.id] < 0:
            raise Conflict(
                f"The shared step {found.name} is archived. Restore it before you add it.",
                field=field,
            )
        result.append({"shared_step_id": found.id, "steps": found.steps_json})
    if (count := len(all_steps(result))) > MAX_STEPS:
        raise Conflict(
            f"This test case would have {count} steps, counting those in shared steps. "
            f"At most {MAX_STEPS} are possible.",
            field="steps",
        )
    return result


def all_steps(stored: StoredSteps) -> list[Step]:
    """Every step of a case in order, also those in shared steps. Step 1 is the first of them."""
    return [
        # Stored steps were checked when they were saved. Later rules must not hide them.
        Step.model_construct(**step)
        for entry in stored
        for step in (entry["steps"] if "shared_step_id" in entry else [entry])
    ]


def search_columns(title: str, preconditions: str, steps: list[Step]) -> dict[str, str]:
    """What searching looks at. It has to change together with the content of a case."""
    body = [preconditions, *(part for s in steps for part in (s.action, s.data, s.expected))]
    return {
        "search_title": plain_words(title),
        "search_body": plain_words("\n".join(body))[:MAX_SEARCH_BODY],
    }


def _add_version(
    session: Session, principal: Principal, case: TestCase, preconditions: str, steps: StoredSteps
) -> None:
    if case.review_status == "approved":  # That was about the version before.
        case.review_status = "none"
    session.add(
        TestCaseVersion(
            project_id=case.project_id,
            test_case_id=case.id,
            version=case.current_version,
            title=case.title,
            preconditions=preconditions,
            steps_json=steps,
            created_by_ref=principal.actor_ref,
        )
    )
    session.flush()


def add_versions(
    session: Session,
    principal: Principal,
    project_id: int,
    steps: ColumnElement[StoredSteps],
    bodies: Mapping[int, str],
) -> None:
    """A new version of many cases, with other steps.

    The database makes the steps out of those in the current version, so that they are never
    all in memory here. `bodies` has the `search_body` that goes with them, by case id.

    `update_case` does the same for one case. Whatever has to happen with every new
    version belongs in both. The caller holds the cases and writes their audit rows.
    """
    # Any number of cases is one row each of a single statement.
    new = (
        func.unnest(cast(list(bodies), ARRAY(BigInteger)), cast(list(bodies.values()), ARRAY(Text)))
        .table_valued(column("case_id", BigInteger), column("body", Text))
        .render_derived(name="new")
    )
    is_new = and_(TestCase.project_id == project_id, TestCase.id == new.c.case_id)
    session.execute(
        insert(TestCaseVersion).from_select(
            [
                "project_id",
                "test_case_id",
                "version",
                "title",
                "preconditions",
                "steps_json",
                "created_by_ref",
            ],
            select(
                TestCase.project_id,
                TestCase.id,
                TestCase.current_version + 1,
                TestCase.title,
                TestCaseVersion.preconditions,
                steps,
                literal(principal.actor_ref),
            )
            .join(new, is_new)
            .join(
                TestCaseVersion,
                and_(OF_CASE, TestCaseVersion.version == TestCase.current_version),
            ),
        )
    )
    session.execute(
        update(TestCase)
        .where(is_new)
        .values(
            current_version=TestCase.current_version + 1,
            revision=TestCase.revision + 1,
            search_body=new.c.body,
            # An approval was about the version before. A waiting case goes on waiting.
            review_status=case(
                (TestCase.review_status == "approved", "none"), else_=TestCase.review_status
            ),
            updated_by_ref=principal.actor_ref,
            updated_at=func.now(),
        )
        .execution_options(synchronize_session=False)
    )


def _touch(session: Session, principal: Principal, case: TestCase) -> None:
    case.revision += 1
    case.updated_by_ref = principal.actor_ref
    case.updated_at = func.now()
    session.flush()


def record_change(
    session: Session, principal: Principal, case: TestCase, action: str, **changes: object
) -> None:
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=case.project_id,
        action=action,
        entity_type="test_case",
        entity_id=case.id,
        changes={"key": case.key_code, **changes},
    )


def authors(*cases: TestCase) -> set[str]:
    return {ref for case in cases for ref in (case.created_by_ref, case.updated_by_ref)}


def _steps(
    version: TestCaseVersion, shared_names: Mapping[str, str]
) -> list[Step | SharedStepInCase]:
    return [
        SharedStepInCase(
            shared_step_id=entry["shared_step_id"],
            name=shared_names[str(entry["shared_step_id"])],
            steps=all_steps([entry]),
        )
        if "shared_step_id" in entry
        else Step.model_construct(**entry)
        for entry in version.steps_json
    ]


def summary(case: TestCase, names: dict[str, str], tags: list[str]) -> CaseSummary:
    return CaseSummary.model_validate(_fields(case, names, tags))


def _fields(case: TestCase, names: dict[str, str], tags: list[str]) -> dict[str, object]:
    return {
        "key": case.key_code,
        "title": case.title,
        "priority": case.priority,
        "kind": case.kind,
        "status": case.status,
        "is_archived": case.is_archived,
        "version": case.current_version,
        "revision": case.revision,
        "tags": tags,
        "created_by": names[case.created_by_ref],
        "created_at": case.created_at,
        "updated_by": names[case.updated_by_ref],
        "updated_at": case.updated_at,
    }


def show_case(session: Session, case: TestCase) -> CaseOut:
    """For a case that this transaction created or locked, so nobody changes it meanwhile."""
    return _full(session, *_read(session, case.project_id, case.key_code))


def _full(
    session: Session,
    case: TestCase,
    current: TestCaseVersion | None,
    tags: list[str],
    shared_names: Mapping[str, str],
    approved_text_by: str | None,
    has_reviews: bool,
) -> CaseOut:
    if current is None:
        raise RuntimeError(f"Test case {case.id} has no version {case.current_version}")
    approver = None if case.approved_by_user_id is None else f"user:{case.approved_by_user_id}"
    refs = {ref for ref in (approver, case.submitted_by_ref) if ref is not None}
    names = actor_names(session, authors(case) | refs)
    review = CaseReview(
        status=case.review_status,
        approved_version=case.reviewed_version,
        approved_by=approver and names[approver],
        approved_at=case.approved_at,
        approved_by_author=approver is not None and approver == approved_text_by,
        submitted_by=case.submitted_by_ref and names[case.submitted_by_ref],
        submitted_at=case.submitted_at,
        has_history=has_reviews,
    )
    return CaseOut.model_validate(
        _fields(case, names, tags)
        | {
            "preconditions": current.preconditions,
            "steps": _steps(current, shared_names),
            "review": review,
        }
    )
