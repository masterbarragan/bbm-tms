from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tms.core.db import Base, CreatedAt


class ImportJob(CreatedAt, Base):
    """An import that went through. A repeated request gets `result_json` back.

    The file itself is not stored.
    """

    __tablename__ = "import_jobs"
    __table_args__ = (UniqueConstraint("project_id", "idempotency_key"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    idempotency_key: Mapped[str]
    request_hash: Mapped[str]
    file_name: Mapped[str]
    format: Mapped[str]
    size_bytes: Mapped[int]
    created_count: Mapped[int]
    updated_count: Mapped[int]
    unchanged_count: Mapped[int]
    error_count: Mapped[int]
    result_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_by_ref: Mapped[str]
