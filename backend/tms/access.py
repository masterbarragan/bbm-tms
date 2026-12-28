"""Who is calling, and what they may do in a project.

Every service that touches project data starts with `open_project`.
"""

import hashlib
import secrets
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from tms.core.errors import Forbidden, NotFound, Unauthorized
from tms.features.accounts.models import User
from tms.features.projects.models import Project, ProjectApiToken, ProjectMember

API_TOKEN_PREFIX = "tms_"  # noqa: S105


class Role(StrEnum):
    VIEWER = "viewer"
    QA_ENGINEER = "qa_engineer"
    QA_LEAD = "qa_lead"
    ADMIN = "admin"

    def includes(self, needed: Role) -> bool:
        order = list(Role)
        return order.index(self) >= order.index(needed)


@dataclass(frozen=True)
class UserPrincipal:
    user: User

    @property
    def actor_ref(self) -> str:
        return f"user:{self.user.id}"


@dataclass(frozen=True)
class TokenPrincipal:
    """A project API token. It only ever reaches the project it belongs to."""

    token_id: int
    project_id: int
    kind: str
    name: str
    role: Role

    @property
    def actor_ref(self) -> str:
        return f"{self.kind}:{self.name}"


Principal = UserPrincipal | TokenPrincipal


@dataclass(frozen=True)
class ProjectAccess:
    project: Project
    role: Role


def require_user(principal: Principal) -> User:
    if not isinstance(principal, UserPrincipal):
        raise Forbidden("This needs a signed-in user, not an API token.")
    return principal.user


def require_superadmin(principal: Principal) -> User:
    user = require_user(principal)
    if not user.is_superadmin:
        raise Forbidden("Only a superadmin can do this.")
    return user


def open_project(
    session: Session, principal: Principal, project_id: int, needed: Role = Role.VIEWER
) -> ProjectAccess:
    """Return the project if the caller has at least the `needed` role in it.

    Outsiders get 404, the same as for a project that does not exist, so they
    cannot find out which projects there are. Superadmins get no exception.
    """
    role: Role | None = None
    if isinstance(principal, TokenPrincipal):
        if principal.project_id == project_id:
            role = principal.role
    else:
        found = session.scalar(
            select(ProjectMember.role).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == principal.user.id,
            )
        )
        role = Role(found) if found else None
    project = session.get(Project, project_id) if role else None
    if role is None or project is None:
        raise NotFound("Project not found.")
    if not role.includes(needed):
        raise Forbidden(f"This needs the {needed.value} role in the project.")
    return ProjectAccess(project, role)


def new_api_token() -> str:
    return API_TOKEN_PREFIX + secrets.token_urlsafe(32)


def hash_api_token(token: str) -> str:
    # The token is 256 random bits, so a plain SHA-256 cannot be guessed back.
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate_token(session: Session, token: str) -> TokenPrincipal:
    row = session.scalar(
        select(ProjectApiToken).where(
            ProjectApiToken.token_hash == hash_api_token(token),
            ProjectApiToken.revoked_at.is_(None),
        )
    )
    if row is None:
        raise Unauthorized("The API token is not valid or was revoked.")
    return TokenPrincipal(
        token_id=row.id,
        project_id=row.project_id,
        kind=row.kind,
        name=row.name,
        role=Role(row.role),
    )
