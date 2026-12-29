from sqlalchemy import and_, delete, func, select, union_all
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tms.access import Principal, Role, open_project, require_user
from tms.actors import actor_names
from tms.core import audit
from tms.core.db import flush_or_conflict
from tms.core.errors import Conflict, NotFound, StaleRevision
from tms.features.cases.models import DeletedCaseKey, TestCase, TestCaseVersion
from tms.features.cases.schemas import (
    CaseCreate,
    CaseOut,
    CasePage,
    CaseSummary,
    CaseUpdate,
    Step,
    VersionOut,
    VersionSummary,
)
from tms.features.projects.models import Project

CONTENT_FIELDS = ("title", "preconditions", "steps")
DETAIL_FIELDS = ("priority", "kind", "status")

NO_CASE = "Test case not found."

_OF_CASE = and_(
    TestCaseVersion.project_id == TestCase.project_id, TestCaseVersion.test_case_id == TestCase.id
)

# Reads take no locks, and each statement sees what is saved at its own moment.
# So what has to fit together in one answer is read with one statement.


def list_cases(
    session: Session,
    principal: Principal,
    project_id: int,
    *,
    archived: bool = False,
    limit: int = 50,
    cursor: int | None = None,
) -> CasePage:
    """Newest first. The cursor is the id of the last case the caller has.

    Ids never move, so cases that come or go meanwhile cannot shift a page.
    """
    open_project(session, principal, project_id)
    in_list = (TestCase.project_id == project_id, TestCase.is_archived.is_(archived))
    count = select(func.count()).select_from(TestCase).where(*in_list)
    query = (
        select(TestCase, count.correlate(None).scalar_subquery())
        .where(*in_list)
        .order_by(TestCase.id.desc())
        .limit(limit + 1)
    )
    if cursor is not None:
        query = query.where(TestCase.id < cursor)
    found = session.execute(query).all()
    cases = [case for case, _ in found[:limit]]
    # An empty first page is an empty list. After a cursor there may be cases before it.
    beyond = 0 if found or cursor is None else session.scalar(count) or 0
    total = found[0][1] if found else beyond
    names = actor_names(session, _authors(*cases))
    return CasePage(
        items=[_summary(case, names) for case in cases],
        total=total,
        next_cursor=str(cases[-1].id) if len(found) > limit else None,
    )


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
        .join(TestCase, _OF_CASE)
        .where(TestCase.project_id == project_id, TestCase.key_code == key.upper())
        .order_by(TestCaseVersion.version.desc())
    ).all()
    if not rows:  # Every case has at least one version.
        raise NotFound(NO_CASE)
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
    _, stored = _read(session, project_id, key, version)
    if stored is None:
        raise NotFound("This test case has no such version.")
    return VersionOut(
        version=stored.version,
        title=stored.title,
        created_by=actor_names(session, {stored.created_by_ref})[stored.created_by_ref],
        created_at=stored.created_at,
        preconditions=stored.preconditions,
        steps=_steps(stored),
    )


def create_case(
    session: Session, principal: Principal, project_id: int, data: CaseCreate
) -> CaseOut:
    open_project(session, principal, project_id, Role.QA_ENGINEER)
    project = _lock_keys(session, project_id)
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
    )
    session.add(case)
    flush_or_conflict(
        session,
        "uq_test_cases_project_id_key_code",
        f"This project already has a test case with the key {case.key_code}.",
        field="key",
    )
    _add_version(session, principal, case, data.preconditions, data.steps)
    _record(
        session,
        principal,
        case,
        "test_case.create",
        title=case.title,
        priority=case.priority,
        kind=case.kind,
        status=case.status,
    )
    return _show(session, case)


def _lock_keys(session: Session, project_id: int) -> Project:
    """Creating and deleting cases take turns in a project.

    So an automatic key is never one that someone else is saving at this moment,
    and a new case knows about a deletion with the same key.
    """
    return session.scalars(
        select(Project)
        .where(Project.id == project_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).one()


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
    open_project(session, principal, project_id, Role.QA_ENGINEER)
    case = _lock_case(session, project_id, key)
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
        "steps": _steps(current),
        **{name: getattr(case, name) for name in DETAIL_FIELDS},
    }
    given = {name: getattr(data, name) for name in data.model_fields_set - {"revision"}}
    changed = {name: value for name, value in given.items() if value != before[name]}
    if not changed:
        return _show(session, case)

    # The versions hold the full text, so the log only says what kind of change it was.
    changes: dict[str, object] = {
        name: {"from": before[name], "to": changed[name]}
        for name in ("title", *DETAIL_FIELDS)
        if name in changed
    }
    for name in DETAIL_FIELDS:
        if name in changed:
            setattr(case, name, changed[name])
    if any(name in changed for name in CONTENT_FIELDS):
        after = before | changed
        case.title = after["title"]
        case.current_version += 1
        _add_version(session, principal, case, after["preconditions"], after["steps"])
        changes["version"] = {"from": current.version, "to": case.current_version}
        changes["content"] = [name for name in CONTENT_FIELDS if name in changed]
    _touch(session, principal, case)
    _record(session, principal, case, "test_case.update", **changes)
    return _show(session, case)


def archive_case(session: Session, principal: Principal, project_id: int, key: str) -> CaseOut:
    return _set_archived(session, principal, project_id, key, archived=True)


def restore_case(session: Session, principal: Principal, project_id: int, key: str) -> CaseOut:
    return _set_archived(session, principal, project_id, key, archived=False)


def _set_archived(
    session: Session, principal: Principal, project_id: int, key: str, *, archived: bool
) -> CaseOut:
    """Doing it again changes nothing."""
    open_project(session, principal, project_id, Role.QA_ENGINEER)
    case = _lock_case(session, project_id, key)
    if case.is_archived != archived:
        case.is_archived = archived
        _touch(session, principal, case)
        action = "test_case.archive" if archived else "test_case.restore"
        _record(session, principal, case, action)
    return _show(session, case)


def delete_case(session: Session, principal: Principal, project_id: int, key: str) -> None:
    """For a case created by mistake. Anything with a history is archived instead."""
    open_project(session, principal, project_id, Role.QA_LEAD)
    require_user(principal)
    _lock_keys(session, project_id)
    case = _lock_case(session, project_id, key)
    if case.current_version > 1:
        raise Conflict(
            f"{case.key_code} has earlier versions and cannot be deleted. Archive it instead."
        )
    deleted = {"last_revision": case.revision}
    session.execute(
        insert(DeletedCaseKey)
        .values(project_id=project_id, key_code=case.key_code, **deleted)
        .on_conflict_do_update(constraint="pk_deleted_test_case_keys", set_=deleted)
    )
    _record(session, principal, case, "test_case.delete", title=case.title)
    session.execute(
        delete(TestCaseVersion).where(
            TestCaseVersion.project_id == project_id, TestCaseVersion.test_case_id == case.id
        )
    )
    session.delete(case)
    session.flush()


def _read(
    session: Session, project_id: int, key: str, version: int | None = None
) -> tuple[TestCase, TestCaseVersion | None]:
    """The case with its current or the given version, both from the same moment."""
    wanted = TestCaseVersion.version == (TestCase.current_version if version is None else version)
    row = session.execute(
        select(TestCase, TestCaseVersion)
        .outerjoin(TestCaseVersion, and_(_OF_CASE, wanted))
        .where(TestCase.project_id == project_id, TestCase.key_code == key.upper())
    ).one_or_none()
    if row is None:
        raise NotFound(NO_CASE)
    return row[0], row[1]


def _lock_case(session: Session, project_id: int, key: str) -> TestCase:
    """Changes to one case take turns, and each sees what the last one saved."""
    case = session.scalar(
        select(TestCase)
        .where(TestCase.project_id == project_id, TestCase.key_code == key.upper())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if case is None:
        raise NotFound(NO_CASE)
    return case


def _version(session: Session, case: TestCase, version: int) -> TestCaseVersion | None:
    return session.scalar(
        select(TestCaseVersion).where(
            TestCaseVersion.project_id == case.project_id,
            TestCaseVersion.test_case_id == case.id,
            TestCaseVersion.version == version,
        )
    )


def _add_version(
    session: Session, principal: Principal, case: TestCase, preconditions: str, steps: list[Step]
) -> None:
    session.add(
        TestCaseVersion(
            project_id=case.project_id,
            test_case_id=case.id,
            version=case.current_version,
            title=case.title,
            preconditions=preconditions,
            steps_json=[step.model_dump() for step in steps],
            created_by_ref=principal.actor_ref,
        )
    )
    session.flush()


def _touch(session: Session, principal: Principal, case: TestCase) -> None:
    case.revision += 1
    case.updated_by_ref = principal.actor_ref
    case.updated_at = func.now()
    session.flush()


def _record(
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


def _authors(*cases: TestCase) -> set[str]:
    return {ref for case in cases for ref in (case.created_by_ref, case.updated_by_ref)}


def _steps(version: TestCaseVersion) -> list[Step]:
    # Stored steps were checked when they were saved. Later rules must not hide them.
    return [Step.model_construct(**step) for step in version.steps_json]


def _summary(case: TestCase, names: dict[str, str]) -> CaseSummary:
    return CaseSummary.model_validate(_fields(case, names))


def _fields(case: TestCase, names: dict[str, str]) -> dict[str, object]:
    return {
        "key": case.key_code,
        "title": case.title,
        "priority": case.priority,
        "kind": case.kind,
        "status": case.status,
        "is_archived": case.is_archived,
        "version": case.current_version,
        "revision": case.revision,
        "created_by": names[case.created_by_ref],
        "created_at": case.created_at,
        "updated_by": names[case.updated_by_ref],
        "updated_at": case.updated_at,
    }


def _show(session: Session, case: TestCase) -> CaseOut:
    """For a case that this transaction created or locked, so nobody changes it meanwhile."""
    return _full(session, case, _version(session, case, case.current_version))


def _full(session: Session, case: TestCase, current: TestCaseVersion | None) -> CaseOut:
    if current is None:
        raise RuntimeError(f"Test case {case.id} has no version {case.current_version}")
    return CaseOut.model_validate(
        _fields(case, actor_names(session, _authors(case)))
        | {"preconditions": current.preconditions, "steps": _steps(current)}
    )
