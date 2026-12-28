from fastapi import APIRouter, Response

from tms.access import ProjectAccess, Role, open_project
from tms.api import PrincipalDep, SessionDep
from tms.features.accounts.models import User
from tms.features.projects import service
from tms.features.projects.models import ProjectApiToken
from tms.features.projects.schemas import (
    MemberAdd,
    MemberOut,
    MemberUpdate,
    ProjectCreate,
    ProjectOut,
    TokenCreate,
    TokenCreated,
    TokenOut,
)

router = APIRouter(prefix="/projects", tags=["projects"])


def _project(access: ProjectAccess) -> ProjectOut:
    project = access.project
    return ProjectOut(id=project.id, name=project.name, slug=project.slug, role=access.role)


def _member(row: tuple[User, Role]) -> MemberOut:
    user, role = row
    return MemberOut(user_id=user.id, email=user.email, name=user.name, role=role)


def _token(token: ProjectApiToken, creator: User) -> TokenOut:
    return TokenOut.model_validate(
        {
            "id": token.id,
            "name": token.name,
            "kind": token.kind,
            "role": token.role,
            "created_by": creator.name,
            "created_at": token.created_at,
            "revoked_at": token.revoked_at,
        }
    )


@router.get("")
def list_projects(session: SessionDep, principal: PrincipalDep) -> list[ProjectOut]:
    return [_project(access) for access in service.list_projects(session, principal)]


@router.post("", status_code=201)
def create_project(body: ProjectCreate, session: SessionDep, principal: PrincipalDep) -> ProjectOut:
    return _project(service.create_project(session, principal, name=body.name, slug=body.slug))


@router.get("/{project_id}")
def get_project(project_id: int, session: SessionDep, principal: PrincipalDep) -> ProjectOut:
    return _project(open_project(session, principal, project_id))


@router.get("/{project_id}/members")
def list_members(project_id: int, session: SessionDep, principal: PrincipalDep) -> list[MemberOut]:
    return [_member(row) for row in service.list_members(session, principal, project_id)]


@router.post("/{project_id}/members", status_code=201)
def add_member(
    project_id: int, body: MemberAdd, session: SessionDep, principal: PrincipalDep
) -> MemberOut:
    return _member(
        service.add_member(session, principal, project_id, email=body.email, role=body.role)
    )


@router.patch("/{project_id}/members/{user_id}")
def change_member_role(
    project_id: int,
    user_id: int,
    body: MemberUpdate,
    session: SessionDep,
    principal: PrincipalDep,
) -> MemberOut:
    return _member(service.change_member_role(session, principal, project_id, user_id, body.role))


@router.delete("/{project_id}/members/{user_id}", status_code=204)
def remove_member(
    project_id: int, user_id: int, session: SessionDep, principal: PrincipalDep
) -> None:
    service.remove_member(session, principal, project_id, user_id)


@router.get("/{project_id}/tokens")
def list_tokens(project_id: int, session: SessionDep, principal: PrincipalDep) -> list[TokenOut]:
    return [_token(*row) for row in service.list_tokens(session, principal, project_id)]


@router.post("/{project_id}/tokens", status_code=201)
def create_token(
    project_id: int,
    body: TokenCreate,
    session: SessionDep,
    principal: PrincipalDep,
    response: Response,
) -> TokenCreated:
    row, creator, token = service.create_token(
        session, principal, project_id, name=body.name, kind=body.kind, role=body.role
    )
    response.headers["Cache-Control"] = "no-store"
    return TokenCreated(**_token(row, creator).model_dump(), token=token)


@router.delete("/{project_id}/tokens/{token_id}", status_code=204)
def revoke_token(
    project_id: int, token_id: int, session: SessionDep, principal: PrincipalDep
) -> None:
    """Revoke a token. Doing it again changes nothing."""
    service.revoke_token(session, principal, project_id, token_id)
