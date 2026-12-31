from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from tms.core.db import Base, CreatedAt

# A is the key and the title, B is the rest. A match in A counts more.
SEARCH_VECTOR = (
    "setweight(to_tsvector('simple'::regconfig, "
    "(translate(lower(key_code), '-'::text, ' '::text) || ' '::text) || search_title), "
    "'A'::\"char\") || "
    "setweight(to_tsvector('simple'::regconfig, search_body), 'B'::\"char\")"
)


class TestCase(CreatedAt, Base):
    __test__ = False  # Not a test class, whatever pytest makes of the name.
    __tablename__ = "test_cases"
    __table_args__ = (
        UniqueConstraint("project_id", "key_code"),
        UniqueConstraint("project_id", "id"),
        CheckConstraint("priority IN ('low', 'medium', 'high', 'critical')", name="priority"),
        CheckConstraint("kind IN ('manual', 'automated')", name="kind"),
        CheckConstraint("status IN ('draft', 'active')", name="status"),
        CheckConstraint(
            "review_status IN ('none', 'pending', 'changes_requested', 'approved')",
            name="review_status",
        ),
        # Whatever writes a new version and forgets to take back the approval fails here.
        CheckConstraint(
            "review_status <> 'approved' OR reviewed_version IS NOT DISTINCT FROM current_version",
            name="approval_is_current",
        ),
        # Serves the review queue, longest waiting first.
        Index(
            "ix_test_cases_review_queue",
            "project_id",
            "submitted_at",
            "id",
            postgresql_where=text("review_status = 'pending'"),
        ),
        # Serves the list. PostgreSQL reads it backwards for newest first.
        Index("ix_test_cases_project_id_is_archived_id", "project_id", "is_archived", "id"),
        # Without fastupdate, new entries go straight into the index. Otherwise they
        # wait in a list that every search reads, until a vacuum that comes late on
        # a database that sleeps.
        Index(
            "ix_test_cases_search_vector",
            "search_vector",
            postgresql_using="gin",
            postgresql_with={"fastupdate": "off"},
        ),
        Index(
            "ix_test_cases_search_title",
            "search_title",
            postgresql_using="gin",
            postgresql_ops={"search_title": "gin_trgm_ops"},
            postgresql_with={"fastupdate": "off"},
        ),
        Index(
            "ix_test_cases_key_code",
            "key_code",
            postgresql_using="gin",
            postgresql_ops={"key_code": "gin_trgm_ops"},
            postgresql_with={"fastupdate": "off"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    key_code: Mapped[str]
    title: Mapped[str]
    priority: Mapped[str]
    kind: Mapped[str]
    status: Mapped[str]
    is_archived: Mapped[bool]
    current_version: Mapped[int]
    """Counts changes to the content."""
    revision: Mapped[int]
    """Counts every change, to notice two people editing at once."""
    created_by_ref: Mapped[str]
    updated_by_ref: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    review_status: Mapped[str] = mapped_column(server_default="none")
    reviewed_version: Mapped[int | None]
    """The last approved version. It stays when the case changes, unlike the status."""
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None]
    submitted_by_ref: Mapped[str | None]
    """Set only while the case is waiting for review, like `submitted_at`."""
    submitted_at: Mapped[datetime | None]
    # Only for searching, and never loaded with a case: they can be long.
    # `search_columns` in the service fills the first two.
    search_title: Mapped[str] = mapped_column(deferred=True)
    search_body: Mapped[str] = mapped_column(deferred=True)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed(SEARCH_VECTOR, persisted=True), deferred=True
    )


class TestCaseVersion(CreatedAt, Base):
    """The content of a case at one version. A trigger refuses every UPDATE."""

    __test__ = False
    __tablename__ = "test_case_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "test_case_id"], ["test_cases.project_id", "test_cases.id"]
        ),
        # For the foreign key of a review.
        UniqueConstraint("project_id", "test_case_id", "version"),
        # Finds the versions that use a shared step, by its id inside the JSON.
        Index(
            "ix_test_case_versions_steps_json",
            "steps_json",
            postgresql_using="gin",
            postgresql_ops={"steps_json": "jsonb_path_ops"},
            postgresql_with={"fastupdate": "off"},
        ),
    )

    project_id: Mapped[int] = mapped_column(BigInteger)
    test_case_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    title: Mapped[str]
    preconditions: Mapped[str]
    steps_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    """Steps, and shared steps as `{"shared_step_id": 4, "steps": [...]}` with their text."""
    created_by_ref: Mapped[str]


class DeletedCaseKey(Base):
    """The key of a deleted case. Automatic numbering passes it over.

    Someone may still type it for a new case. That one starts after
    `last_revision`, so what was read from the old case never fits the new one.
    """

    __tablename__ = "deleted_test_case_keys"

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    key_code: Mapped[str] = mapped_column(primary_key=True)
    last_revision: Mapped[int]
