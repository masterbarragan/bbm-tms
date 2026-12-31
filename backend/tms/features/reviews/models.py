from sqlalchemy import BigInteger, CheckConstraint, ForeignKeyConstraint, Identity, Index
from sqlalchemy.orm import Mapped, mapped_column

from tms.core.db import Base, CreatedAt


class TestCaseReview(CreatedAt, Base):
    """One thing that happened in the review of a case. A trigger refuses UPDATE and DELETE."""

    __test__ = False  # Not a test class, whatever pytest makes of the name.
    __tablename__ = "test_case_reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "test_case_id", "version"],
            [
                "test_case_versions.project_id",
                "test_case_versions.test_case_id",
                "test_case_versions.version",
            ],
            name="fk_test_case_reviews_project_id_test_case_versions",
        ),
        CheckConstraint(
            "action IN ('submitted', 'commented', 'changes_requested', 'approved', 'withdrawn')",
            name="action",
        ),
        Index("ix_test_case_reviews_case", "project_id", "test_case_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    project_id: Mapped[int] = mapped_column(BigInteger)
    test_case_id: Mapped[int] = mapped_column(BigInteger)
    version: Mapped[int]
    action: Mapped[str]
    comment: Mapped[str]
    actor_ref: Mapped[str]
