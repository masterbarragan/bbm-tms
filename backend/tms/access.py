"""Who is calling, and what they may do in a project.

Every service that touches project data starts with `open_project`, or with
`lock_project` if it changes what the project consists of.
"""

import hashlib
import secrets
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import ColumnElement, select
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


def lock_project(
    session: Session, principal: Principal, project_id: int, needed: Role
) -> ProjectAccess:
    """Open the project for a change to what it consists of. Such changes take turns.

    Call it instead of `open_project` to create or delete a test case, to change
    the tags of the project or of a case, to change a shared step, and to change
    members. The order of locks is the same everywhere, so that no two requests ever
    wait for each other:

    1. the project, with this function, before anything else
    2. shared steps, in the order of their ids: `hold_shared_steps` for saving a case
       that uses them, and a full lock for changing one
    3. test cases, in the order of their ids if there are several

    Never ask for a lock while holding one further down. Tags have no lock of
    their own: whoever may change them holds the project. A change of a case that
    leaves its tags alone, such as archiving, only locks the case, and then calls
    `check_again`.
    """
    # Before the lock too, so that nobody without the role makes others wait.
    open_project(session, principal, project_id, needed)
    session.scalars(
        select(Project)
        .where(Project.id == project_id)
        # Writing a row that belongs to the project, such as an audit row, goes on.
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).one()
    return check_again(session, principal, project_id, needed)


def check_again(
    session: Session, principal: Principal, project_id: int, needed: Role
) -> ProjectAccess:
    """Call this after waiting for a lock: the caller may have lost the right meanwhile."""
    if isinstance(principal, TokenPrincipal):
        # The role of a token never changes, but the token can be revoked.
        _active_token(session, ProjectApiToken.id == principal.token_id)
    return open_project(session, principal, project_id, needed)


def new_api_token() -> str:
    return API_TOKEN_PREFIX + secrets.token_urlsafe(32)


def hash_api_token(token: str) -> str:
    # The token is 256 random bits, so a plain SHA-256 cannot be guessed back.
    return hashlib.sha256(token.encode()).hexdigest()


def _active_token(session: Session, which: ColumnElement[bool]) -> ProjectApiToken:
    row = session.scalar(select(ProjectApiToken).where(which, ProjectApiToken.revoked_at.is_(None)))
    if row is None:
        raise Unauthorized("The API token is not valid or was revoked.")
    return row


def authenticate_token(session: Session, token: str) -> TokenPrincipal:
    row = _active_token(session, ProjectApiToken.token_hash == hash_api_token(token))
    return TokenPrincipal(
        token_id=row.id,
        project_id=row.project_id,
        kind=row.kind,
        name=row.name,
        role=Role(row.role),
    )
