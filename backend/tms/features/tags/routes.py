from fastapi import APIRouter

from tms.api import PrincipalDep, SessionDep
from tms.features.tags import service
from tms.features.tags.schemas import BulkResult, BulkTags, TagOut, TagWrite

router = APIRouter(prefix="/projects/{project_id}", tags=["tags"])


@router.get("/tags")
def list_tags(project_id: int, session: SessionDep, principal: PrincipalDep) -> list[TagOut]:
    return service.list_tags(session, principal, project_id)


@router.post("/tags", status_code=201)
def create_tag(
    project_id: int, body: TagWrite, session: SessionDep, principal: PrincipalDep
) -> TagOut:
    return service.create_tag(session, principal, project_id, body.name)


@router.patch("/tags/{tag_id}")
def rename_tag(
    project_id: int, tag_id: int, body: TagWrite, session: SessionDep, principal: PrincipalDep
) -> TagOut:
    return service.rename_tag(session, principal, project_id, tag_id, body.name)


@router.delete("/tags/{tag_id}", status_code=204)
def delete_tag(
    project_id: int,
    tag_id: int,
    session: SessionDep,
    principal: PrincipalDep,
    remove_from_cases: bool = False,
) -> None:
    """Refused while cases have the tag, unless `remove_from_cases` is true."""
    service.delete_tag(session, principal, project_id, tag_id, remove_from_cases=remove_from_cases)


@router.post("/test-cases/bulk-tags")
def change_many(
    project_id: int, body: BulkTags, session: SessionDep, principal: PrincipalDep
) -> BulkResult:
    """Add and remove tags on up to 500 cases. If one cannot change, none does."""
    return service.change_many(session, principal, project_id, body)
