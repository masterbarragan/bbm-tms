from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tms.access import (
    Principal,
    ProjectAccess,
    Role,
    TokenPrincipal,
    hash_api_token,
    new_api_token,
    open_project,
    require_superadmin,
    require_user,
)
from tms.core import audit
from tms.core.db import flush_or_conflict
from tms.core.errors import Conflict, NotFound
from tms.features.accounts.models import User
from tms.features.accounts.service import normalize_email
from tms.features.projects.models import Project, ProjectApiToken, ProjectMember


def list_projects(session: Session, principal: Principal) -> list[ProjectAccess]:
    if isinstance(principal, TokenPrincipal):
        return [open_project(session, principal, principal.project_id)]
    rows = session.execute(
        select(Project, ProjectMember.role)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(ProjectMember.user_id == principal.user.id)
        .order_by(func.lower(Project.name), Project.id)
    )
    return [ProjectAccess(project, Role(role)) for project, role in rows]


def create_project(
    session: Session, principal: Principal, *, name: str, slug: str
) -> ProjectAccess:
    """Create a project with the caller as its first admin."""
    user = require_superadmin(principal)
    project = Project(name=name, slug=slug)
    session.add(project)
    flush_or_conflict(session, "uq_projects_slug", "A project with this slug already exists.")
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=project.id,
        action="project.create",
        entity_type="project",
        entity_id=project.id,
        changes={"name": name, "slug": slug},
    )
    _add_member(session, principal, project.id, user, Role.ADMIN)
    return ProjectAccess(project, Role.ADMIN)


def list_members(
    session: Session, principal: Principal, project_id: int
) -> list[tuple[User, Role]]:
    open_project(session, principal, project_id)
    rows = session.execute(
        select(User, ProjectMember.role)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id)
        .order_by(func.lower(User.name), User.id)
    )
    return [(user, Role(role)) for user, role in rows]


def add_member(
    session: Session, principal: Principal, project_id: int, *, email: str, role: Role
) -> tuple[User, Role]:
    open_project(session, principal, project_id, Role.ADMIN)
    user = session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        raise NotFound("No user has this email. A superadmin has to create the user first.")
    _add_member(session, principal, project_id, user, role)
    return user, role


def _add_member(
    session: Session, principal: Principal, project_id: int, user: User, role: Role
) -> None:
    session.add(ProjectMember(project_id=project_id, user_id=user.id, role=role.value))
    flush_or_conflict(session, "pk_project_members", "This user is already a member.")
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=project_id,
        action="member.add",
        entity_type="project_member",
        entity_id=user.id,
        changes={"role": role.value},
    )


def change_member_role(
    session: Session, principal: Principal, project_id: int, user_id: int, role: Role
) -> tuple[User, Role]:
    user, member = _lock_member(session, principal, project_id, user_id)
    if member.role == role.value:
        return user, role
    if role is not Role.ADMIN:
        _keep_one_admin(session, member)
    before, member.role = member.role, role.value
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=project_id,
        action="member.change_role",
        entity_type="project_member",
        entity_id=user_id,
        changes={"role": {"from": before, "to": role.value}},
    )
    return user, role


def remove_member(session: Session, principal: Principal, project_id: int, user_id: int) -> None:
    _, member = _lock_member(session, principal, project_id, user_id)
    _keep_one_admin(session, member)
    session.delete(member)
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=project_id,
        action="member.remove",
        entity_type="project_member",
        entity_id=user_id,
        changes={"role": member.role},
    )


def _lock_member(
    session: Session, principal: Principal, project_id: int, user_id: int
) -> tuple[User, ProjectMember]:
    """Lock the project, then check the caller and load the member.

    The lock makes role changes in one project take turns. Without it, two
    admins removing each other at the same moment would leave no admin.
    """
    open_project(session, principal, project_id, Role.ADMIN)
    session.execute(select(Project.id).where(Project.id == project_id).with_for_update())
    # Checked again: the caller may have lost the role while waiting.
    open_project(session, principal, project_id, Role.ADMIN)
    row = session.execute(
        select(User, ProjectMember)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
    ).one_or_none()
    if row is None:
        raise NotFound("This user is not a member of the project.")
    return row[0], row[1]


def _keep_one_admin(session: Session, member: ProjectMember) -> None:
    if member.role != Role.ADMIN:
        return
    others = session.scalar(
        select(func.count())
        .select_from(ProjectMember)
        .where(
            ProjectMember.project_id == member.project_id,
            ProjectMember.role == Role.ADMIN.value,
            ProjectMember.user_id != member.user_id,
        )
    )
    if not others:
        raise Conflict("A project needs at least one admin. Make someone else an admin first.")


def list_tokens(
    session: Session, principal: Principal, project_id: int
) -> list[tuple[ProjectApiToken, User]]:
    """Each token with the user who created it."""
    open_project(session, principal, project_id, Role.ADMIN)
    rows = session.execute(
        select(ProjectApiToken, User)
        .join(User, User.id == ProjectApiToken.created_by_user_id)
        .where(ProjectApiToken.project_id == project_id)
        .order_by(ProjectApiToken.id.desc())
    )
    return [(token, user) for token, user in rows]


def create_token(
    session: Session, principal: Principal, project_id: int, *, name: str, kind: str, role: Role
) -> tuple[ProjectApiToken, User, str]:
    """Returns the row, its creator and the token itself, which is not stored anywhere."""
    open_project(session, principal, project_id, Role.ADMIN)
    creator = require_user(principal)
    token = new_api_token()
    row = ProjectApiToken(
        project_id=project_id,
        name=name,
        kind=kind,
        role=role.value,
        token_hash=hash_api_token(token),
        created_by_user_id=creator.id,
    )
    session.add(row)
    flush_or_conflict(
        session,
        "uq_project_api_tokens_project_id_name",
        "This project already has, or had, a token with this name. Choose another name.",
    )
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=project_id,
        action="token.create",
        entity_type="project_api_token",
        entity_id=row.id,
        changes={"name": name, "kind": kind, "role": role.value},
    )
    return row, creator, token


def revoke_token(session: Session, principal: Principal, project_id: int, token_id: int) -> None:
    open_project(session, principal, project_id, Role.ADMIN)
    row = session.scalar(
        select(ProjectApiToken)
        .where(ProjectApiToken.project_id == project_id, ProjectApiToken.id == token_id)
        .with_for_update()
    )
    if row is None:
        raise NotFound("Token not found.")
    if row.revoked_at is not None:
        return
    row.revoked_at = datetime.now(UTC)
    audit.record(
        session,
        actor_ref=principal.actor_ref,
        project_id=project_id,
        action="token.revoke",
        entity_type="project_api_token",
        entity_id=row.id,
        changes={"name": row.name},
    )
