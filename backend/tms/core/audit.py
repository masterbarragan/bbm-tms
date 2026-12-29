from collections.abc import Mapping
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, insert
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from tms.core.db import Base, CreatedAt


class AuditLog(CreatedAt, Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"))
    actor_ref: Mapped[str]
    action: Mapped[str]
    entity_type: Mapped[str]
    entity_id: Mapped[str]
    changes_json: Mapped[dict[str, Any]] = mapped_column(JSONB)


def record(
    session: Session,
    *,
    actor_ref: str,
    action: str,
    entity_type: str,
    entity_id: object,
    project_id: int | None = None,
    changes: dict[str, Any] | None = None,
) -> None:
    """Add an audit row to the caller's transaction. Call it in every mutation.

    Never put secrets in `changes`.
    """
    session.add(
        AuditLog(
            project_id=project_id,
            actor_ref=actor_ref,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            changes_json=changes or {},
        )
    )


def record_many(
    session: Session,
    *,
    actor_ref: str,
    project_id: int,
    action: str,
    entity_type: str,
    changes: Mapping[int, dict[str, Any]],
) -> None:
    """One audit row for each thing that changed, by its id, in a single statement."""
    session.execute(
        insert(AuditLog),
        [
            {
                "project_id": project_id,
                "actor_ref": actor_ref,
                "action": action,
                "entity_type": entity_type,
                "entity_id": str(entity_id),
                "changes_json": change,
            }
            for entity_id, change in changes.items()
        ],
    )
