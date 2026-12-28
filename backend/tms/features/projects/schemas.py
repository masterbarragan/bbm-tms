from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from tms.access import Role
from tms.features.accounts.schemas import Email, Name

Slug = Annotated[
    str, StringConstraints(min_length=2, max_length=50, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
]
TokenKind = Literal["ci", "agent"]
TokenRole = Literal[Role.VIEWER, Role.QA_ENGINEER, Role.QA_LEAD]


class ProjectCreate(BaseModel):
    name: Name
    slug: Slug


class ProjectOut(BaseModel):
    id: int
    name: str
    slug: str
    role: Role
    """The caller's role in the project."""


class MemberAdd(BaseModel):
    email: Email
    role: Role


class MemberUpdate(BaseModel):
    role: Role


class MemberOut(BaseModel):
    user_id: int
    email: str
    name: str
    role: Role


class TokenCreate(BaseModel):
    name: Slug
    kind: TokenKind
    role: TokenRole


class TokenOut(BaseModel):
    id: int
    name: str
    kind: TokenKind
    role: Role
    created_by: str
    """Name of the user who created it, who may have left the project since."""
    created_at: datetime
    revoked_at: datetime | None


class TokenCreated(TokenOut):
    token: str
    """The token itself. This response is the only place it ever appears."""
