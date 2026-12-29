from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from tms.core.db import Base, CreatedAt


class Project(CreatedAt, Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)
    last_case_number: Mapped[int] = mapped_column(BigInteger, server_default="0")
    """The last number tried for an automatic test case key. It never goes down."""


class ProjectMember(CreatedAt, Base):
    __tablename__ = "project_members"
    __table_args__ = (
        CheckConstraint("role IN ('viewer', 'qa_engineer', 'qa_lead', 'admin')", name="role"),
    )

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    role: Mapped[str]


class ProjectApiToken(CreatedAt, Base):
    __tablename__ = "project_api_tokens"
    __table_args__ = (
        # Revoked tokens keep their name, so `ci:<name>` in the audit log always
        # means one token.
        UniqueConstraint("project_id", "name"),
        CheckConstraint("kind IN ('ci', 'agent')", name="kind"),
        CheckConstraint("role IN ('viewer', 'qa_engineer', 'qa_lead')", name="role"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]
    kind: Mapped[str]
    role: Mapped[str]
    token_hash: Mapped[str] = mapped_column(unique=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    revoked_at: Mapped[datetime | None]
