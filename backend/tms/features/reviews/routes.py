from typing import Annotated

from fastapi import APIRouter, Query

from tms.api import PrincipalDep, SessionDep
from tms.features.cases.schemas import CaseOut
from tms.features.reviews import service
from tms.features.reviews.schemas import (
    ReviewCreate,
    ReviewOut,
    ReviewQueue,
    ReviewSubmit,
    ReviewWithdraw,
)

router = APIRouter(prefix="/projects/{project_id}", tags=["reviews"])


@router.get("/reviews/queue")
def list_waiting(
    project_id: int,
    session: SessionDep,
    principal: PrincipalDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(description="`next_cursor` of the page before")] = None,
) -> ReviewQueue:
    return service.list_waiting(session, principal, project_id, limit=limit, cursor=cursor)


@router.post("/test-cases/{key}/submit-review")
def submit_review(
    project_id: int, key: str, body: ReviewSubmit, session: SessionDep, principal: PrincipalDep
) -> CaseOut:
    return service.submit_review(session, principal, project_id, key, body)


@router.post("/test-cases/{key}/withdraw-review")
def withdraw_review(
    project_id: int,
    key: str,
    session: SessionDep,
    principal: PrincipalDep,
    body: ReviewWithdraw | None = None,
) -> CaseOut:
    return service.withdraw_review(session, principal, project_id, key, body or ReviewWithdraw())


@router.post("/test-cases/{key}/reviews", status_code=201)
def add_review(
    project_id: int, key: str, body: ReviewCreate, session: SessionDep, principal: PrincipalDep
) -> ReviewOut:
    """Comment, ask for changes or approve. An API token cannot approve."""
    return service.add_review(session, principal, project_id, key, body)


@router.get("/test-cases/{key}/reviews")
def list_reviews(
    project_id: int, key: str, session: SessionDep, principal: PrincipalDep
) -> list[ReviewOut]:
    return service.list_reviews(session, principal, project_id, key)
