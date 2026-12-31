from sqlalchemy import (
    BigInteger,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from tms.core.db import Base, CreatedAt


class Tag(CreatedAt, Base):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("project_id", "name"),
        UniqueConstraint("project_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]


class TestCaseTag(Base):
    """The project is part of both foreign keys, so a case never gets another project's tag."""

    __test__ = False
    __tablename__ = "test_case_tags"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "test_case_id"], ["test_cases.project_id", "test_cases.id"]
        ),
        ForeignKeyConstraint(["project_id", "tag_id"], ["tags.project_id", "tags.id"]),
        Index("ix_test_case_tags_tag_id_test_case_id", "tag_id", "test_case_id"),
    )

    project_id: Mapped[int] = mapped_column(BigInteger)
    test_case_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tag_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
