from typing import Annotated

from fastapi import APIRouter, Query

from tms.api import PrincipalDep, SessionDep
from tms.features.cases import search, service
from tms.features.cases.schemas import (
    CaseCreate,
    CaseOut,
    CasePage,
    CaseSearch,
    CaseUpdate,
    VersionOut,
    VersionSummary,
)

router = APIRouter(prefix="/projects/{project_id}/test-cases", tags=["test cases"])


@router.get("")
def list_cases(
    project_id: int,
    session: SessionDep,
    principal: PrincipalDep,
    archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[int | None, Query(description="`next_cursor` of the page before")] = None,
) -> CasePage:
    return search.list_cases(
        session, principal, project_id, archived=archived, limit=limit, cursor=cursor
    )


@router.post("", status_code=201)
def create_case(
    project_id: int, body: CaseCreate, session: SessionDep, principal: PrincipalDep
) -> CaseOut:
    return service.create_case(session, principal, project_id, body)


# Before /{key}, which would take "search" for the key of a case.
@router.get("/search")
def search_cases(
    project_id: int,
    filters: Annotated[CaseSearch, Query()],
    session: SessionDep,
    principal: PrincipalDep,
) -> CasePage:
    return search.search_cases(session, principal, project_id, filters)


@router.get("/{key}")
def get_case(project_id: int, key: str, session: SessionDep, principal: PrincipalDep) -> CaseOut:
    return service.get_case(session, principal, project_id, key)


@router.patch("/{key}")
def update_case(
    project_id: int, key: str, body: CaseUpdate, session: SessionDep, principal: PrincipalDep
) -> CaseOut:
    """Change the given fields. `steps` replaces the whole list."""
    return service.update_case(session, principal, project_id, key, body)


@router.post("/{key}/archive")
def archive_case(
    project_id: int, key: str, session: SessionDep, principal: PrincipalDep
) -> CaseOut:
    return service.archive_case(session, principal, project_id, key)


@router.post("/{key}/restore")
def restore_case(
    project_id: int, key: str, session: SessionDep, principal: PrincipalDep
) -> CaseOut:
    return service.restore_case(session, principal, project_id, key)


@router.delete("/{key}", status_code=204)
def delete_case(project_id: int, key: str, session: SessionDep, principal: PrincipalDep) -> None:
    """Delete a case that is still at version 1. Not possible with an API token."""
    service.delete_case(session, principal, project_id, key)


@router.get("/{key}/versions")
def list_versions(
    project_id: int, key: str, session: SessionDep, principal: PrincipalDep
) -> list[VersionSummary]:
    return service.list_versions(session, principal, project_id, key)


@router.get("/{key}/versions/{version}")
def get_version(
    project_id: int, key: str, version: int, session: SessionDep, principal: PrincipalDep
) -> VersionOut:
    return service.get_version(session, principal, project_id, key, version)
