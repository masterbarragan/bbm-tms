"""Reviews of test cases. An approval belongs to one version of a case.

What takes an approval back when a case changes is next to what writes new versions, in
`cases/service.py`. Every change here locks the case, so a decision and an edit take turns.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, func, select, true
from sqlalchemy.orm import Session

from tms.access import Principal, Role, UserPrincipal, open_project, require_user
from tms.actors import actor_names
from tms.core.errors import CaseNotFound, Conflict, Forbidden, Invalid, NotFound, StaleVersion
from tms.core.paging import SortKey, comes_after, read_cursor, write_cursor
from tms.features.cases.models import TestCase, TestCaseVersion
from tms.features.cases.schemas import CaseOut
from tms.features.cases.service import NO_CASE, lock_case, record_change, show_case
from tms.features.reviews.models import TestCaseReview
from tms.features.reviews.schemas import (
    Action,
    ReviewCreate,
    ReviewOut,
    ReviewQueue,
    ReviewSubmit,
    ReviewWithdraw,
    WaitingCase,
)

_OF_VERSION = and_(
    TestCaseVersion.project_id == TestCaseReview.project_id,
    TestCaseVersion.test_case_id == TestCaseReview.test_case_id,
    TestCaseVersion.version == TestCaseReview.version,
)
_LONGEST_WAITING = [
    SortKey(TestCase.submitted_at, False, datetime.fromisoformat),
    SortKey(TestCase.id, False, int),
]
_AUDIT_ACTIONS: dict[Action, str] = {
    "submitted": "submit_review",
    "withdrawn": "withdraw_review",
    "commented": "comment",
    "changes_requested": "request_changes",
    "approved": "approve",
}


def submit_review(
    session: Session, principal: Principal, project_id: int, key: str, data: ReviewSubmit
) -> CaseOut:
    case = _lock_for_review(session, principal, project_id, key, Role.QA_ENGINEER)
    _check_same_case(case, data.case_created_at)
    _check_current(session, case, data.version)
    if case.review_status == "pending":
        raise Conflict(f"{case.key_code} is already waiting for review.")
    if case.review_status == "approved":
        raise Conflict(f"Version {case.current_version} of {case.key_code} is already approved.")
    case.review_status = "pending"
    case.submitted_by_ref = principal.actor_ref
    case.submitted_at = func.now()
    _add(session, principal, case, case.current_version, "submitted", data.comment)
    return show_case(session, case)


def withdraw_review(
    session: Session, principal: Principal, project_id: int, key: str, data: ReviewWithdraw
) -> CaseOut:
    case = _lock_for_review(session, principal, project_id, key, Role.QA_ENGINEER)
    _check_same_case(case, data.case_created_at)
    _check_waiting(case)
    _leave_queue(case, "none")
    _add(session, principal, case, case.current_version, "withdrawn", "")
    return show_case(session, case)


def add_review(
    session: Session, principal: Principal, project_id: int, key: str, data: ReviewCreate
) -> ReviewOut:
    """A comment, or a decision about a waiting case."""
    needed = Role.QA_ENGINEER if data.decision == "comment" else Role.QA_LEAD
    open_project(session, principal, project_id, needed)
    if data.decision == "approve" and not isinstance(principal, UserPrincipal):
        raise Forbidden("Only a signed-in person can approve a case.")
    if data.decision != "approve" and not data.comment:
        raise Invalid("Write a comment.", field="comment")
    if data.decision == "approve" and data.case_created_at is None:
        raise Invalid("Send `created_at` of the test case you have read.", field="case_created_at")

    case = _lock_for_review(session, principal, project_id, key, needed)
    _check_same_case(case, data.case_created_at)
    if data.decision == "comment":
        # Also about an earlier version: it stays true for that one.
        if not 1 <= data.version <= case.current_version:
            raise NotFound("This test case has no such version.")
        return _add(session, principal, case, data.version, "commented", data.comment)

    _check_current(session, case, data.version)
    _check_waiting(case)
    if data.decision == "request_changes":
        _leave_queue(case, "changes_requested")
        return _add(
            session, principal, case, case.current_version, "changes_requested", data.comment
        )
    _leave_queue(case, "approved")
    case.reviewed_version = case.current_version
    case.approved_by_user_id = require_user(principal).id
    case.approved_at = func.now()
    return _add(session, principal, case, case.current_version, "approved", data.comment)


def list_reviews(
    session: Session, principal: Principal, project_id: int, key: str
) -> list[ReviewOut]:
    """Everything that happened in the reviews of a case, newest first."""
    open_project(session, principal, project_id)
    # The case is there even without reviews, and without it there is no row at all.
    rows = session.execute(
        select(TestCaseReview, TestCaseVersion.created_by_ref)
        .select_from(TestCase)
        .outerjoin(
            TestCaseReview,
            and_(
                TestCaseReview.project_id == TestCase.project_id,
                TestCaseReview.test_case_id == TestCase.id,
            ),
        )
        .outerjoin(TestCaseVersion, _OF_VERSION)
        .where(TestCase.project_id == project_id, TestCase.key_code == key.upper())
        .order_by(TestCaseReview.id.desc())
    ).all()
    if not rows:
        raise CaseNotFound(NO_CASE)
    found = [(review, author) for review, author in rows if review is not None]
    names = actor_names(session, {review.actor_ref for review, _ in found})
    return [_out(review, author, names) for review, author in found]


def list_waiting(
    session: Session,
    principal: Principal,
    project_id: int,
    *,
    limit: int = 50,
    cursor: str | None = None,
) -> ReviewQueue:
    """The cases that wait for a review, longest first. Archived ones are left out."""
    open_project(session, principal, project_id)
    fingerprint = f"review-queue-{project_id}"
    after = None if cursor is None else read_cursor(cursor, fingerprint, _LONGEST_WAITING)
    waiting = and_(
        TestCase.project_id == project_id,
        TestCase.review_status == "pending",
        TestCase.is_archived.is_(False),
    )
    columns: list[ColumnElement[Any]] = [TestCase.submitted_at.expression, TestCase.id.expression]
    on_page = select(TestCase.id).where(waiting).order_by(*columns).limit(limit + 1)
    if after is not None:
        on_page = on_page.where(comes_after(_LONGEST_WAITING, columns, after))
    page = on_page.subquery("page")
    total = select(func.count().label("total")).where(waiting).subquery("total")
    # One statement, so that the total and the cases fit together. The total is there
    # even if the page has no case.
    rows = session.execute(
        select(total.c.total, TestCase)
        .select_from(total)
        .outerjoin(page, true())
        .outerjoin(TestCase, TestCase.id == page.c.id)
        .order_by(*columns)
    ).all()
    found = [case for _, case in rows if case is not None]
    shown = found[:limit]
    names = actor_names(session, {str(case.submitted_by_ref) for case in shown})
    return ReviewQueue(
        items=[
            WaitingCase(
                key=case.key_code,
                title=case.title,
                priority=case.priority,
                version=case.current_version,
                approved_version=case.reviewed_version,
                submitted_by=names[str(case.submitted_by_ref)],
                submitted_at=case.submitted_at,
            )
            for case in shown
        ],
        total=rows[0][0],
        next_cursor=write_cursor(fingerprint, [shown[-1].submitted_at, shown[-1].id])
        if len(found) > limit
        else None,
    )


def _lock_for_review(
    session: Session, principal: Principal, project_id: int, key: str, needed: Role
) -> TestCase:
    case = lock_case(session, principal, project_id, key, needed)
    if case.is_archived:
        raise Conflict("This test case is archived. Restore it before it can be reviewed.")
    return case


def _check_same_case(case: TestCase, created_at: datetime | None) -> None:
    if created_at is not None and created_at != case.created_at:
        raise StaleVersion(
            f"{case.key_code} was deleted, and is now another test case. Nothing was saved."
        )


def _check_current(session: Session, case: TestCase, version: int) -> None:
    if version == case.current_version:
        return
    if not 1 <= version <= case.current_version:
        raise StaleVersion(
            f"{case.key_code} has no version {version}. It is at version {case.current_version}. "
            "Nothing was saved."
        )
    author = session.scalars(
        select(TestCaseVersion.created_by_ref).where(
            TestCaseVersion.project_id == case.project_id,
            TestCaseVersion.test_case_id == case.id,
            TestCaseVersion.version == case.current_version,
        )
    ).one()
    raise StaleVersion(
        f"{actor_names(session, {author})[author]} changed {case.key_code}, and it is now at "
        f"version {case.current_version}. Nothing was saved. Read that version first."
    )


def _check_waiting(case: TestCase) -> None:
    if case.review_status != "pending":
        raise Conflict(f"{case.key_code} is not waiting for review. Nothing was saved.")


def _leave_queue(case: TestCase, status: str) -> None:
    case.review_status = status
    case.submitted_by_ref = None
    case.submitted_at = None


def _add(
    session: Session, principal: Principal, case: TestCase, version: int, action: Action, text: str
) -> ReviewOut:
    review = TestCaseReview(
        project_id=case.project_id,
        test_case_id=case.id,
        version=version,
        action=action,
        comment=text,
        actor_ref=principal.actor_ref,
    )
    session.add(review)
    # The comment itself is in the review, which never changes.
    record_change(session, principal, case, f"test_case.{_AUDIT_ACTIONS[action]}", version=version)
    session.flush()
    author = session.scalars(
        select(TestCaseVersion.created_by_ref).where(
            TestCaseVersion.project_id == case.project_id,
            TestCaseVersion.test_case_id == case.id,
            TestCaseVersion.version == version,
        )
    ).one()
    return _out(review, author, actor_names(session, {review.actor_ref}))


def _out(review: TestCaseReview, author: str, names: dict[str, str]) -> ReviewOut:
    return ReviewOut.model_validate(
        {
            "id": review.id,
            "version": review.version,
            "action": review.action,
            "comment": review.comment,
            "by_author": review.actor_ref == author,
            "created_by": names[review.actor_ref],
            "created_at": review.created_at,
        }
    )
