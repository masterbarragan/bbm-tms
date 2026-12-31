from typing import Annotated

from fastapi import APIRouter, Query

from tms.api import PrincipalDep, SessionDep
from tms.features.shared_steps import service
from tms.features.shared_steps.schemas import (
    SharedStepCreate,
    SharedStepOut,
    SharedStepPage,
    SharedStepSearch,
    SharedStepUpdate,
    SharedStepUpdated,
    UsingCasePage,
)

router = APIRouter(prefix="/projects/{project_id}/shared-steps", tags=["shared steps"])


@router.get("")
def list_shared_steps(
    project_id: int,
    filters: Annotated[SharedStepSearch, Query()],
    session: SessionDep,
    principal: PrincipalDep,
) -> SharedStepPage:
    return service.list_shared_steps(session, principal, project_id, filters)


@router.post("", status_code=201)
def create_shared_step(
    project_id: int, body: SharedStepCreate, session: SessionDep, principal: PrincipalDep
) -> SharedStepOut:
    return service.create_shared_step(session, principal, project_id, body)


@router.get("/{shared_step_id}")
def get_shared_step(
    project_id: int, shared_step_id: int, session: SessionDep, principal: PrincipalDep
) -> SharedStepOut:
    return service.get_shared_step(session, principal, project_id, shared_step_id)


@router.patch("/{shared_step_id}")
def update_shared_step(
    project_id: int,
    shared_step_id: int,
    body: SharedStepUpdate,
    session: SessionDep,
    principal: PrincipalDep,
) -> SharedStepUpdated:
    """Change the given fields. Other `steps` make a new version of every case that uses it."""
    return service.update_shared_step(session, principal, project_id, shared_step_id, body)


@router.post("/{shared_step_id}/archive")
def archive_shared_step(
    project_id: int, shared_step_id: int, session: SessionDep, principal: PrincipalDep
) -> SharedStepOut:
    return service.set_archived(session, principal, project_id, shared_step_id, archived=True)


@router.post("/{shared_step_id}/restore")
def restore_shared_step(
    project_id: int, shared_step_id: int, session: SessionDep, principal: PrincipalDep
) -> SharedStepOut:
    return service.set_archived(session, principal, project_id, shared_step_id, archived=False)


@router.delete("/{shared_step_id}", status_code=204)
def delete_shared_step(
    project_id: int, shared_step_id: int, session: SessionDep, principal: PrincipalDep
) -> None:
    """Delete one that no case ever used. Not possible with an API token."""
    service.delete_shared_step(session, principal, project_id, shared_step_id)


@router.get("/{shared_step_id}/cases")
def list_using_cases(
    project_id: int,
    shared_step_id: int,
    session: SessionDep,
    principal: PrincipalDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[int | None, Query(description="`next_cursor` of the page before")] = None,
) -> UsingCasePage:
    return service.list_using_cases(
        session, principal, project_id, shared_step_id, limit=limit, cursor=cursor
    )
