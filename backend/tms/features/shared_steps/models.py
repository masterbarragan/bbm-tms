from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tms.core.db import Base, CreatedAt


class SharedStep(CreatedAt, Base):
    """Steps that several cases use.

    Every version of a case holds a copy of the text. The copy in the current version
    of a case is always the same as here, also for archived cases.
    """

    __tablename__ = "shared_steps"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]
    steps_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    is_archived: Mapped[bool]
    revision: Mapped[int]
    """Counts every change, to notice two people editing at once."""
    created_by_ref: Mapped[str]
    updated_by_ref: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
