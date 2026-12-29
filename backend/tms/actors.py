"""Turns the `actor_ref` stored with a change into a name people recognise."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from tms.features.accounts.models import User

TOKEN_KINDS = {"agent": "AI agent", "ci": "CI pipeline"}


def actor_names(session: Session, refs: Iterable[str]) -> dict[str, str]:
    """Names for all `refs` with one query, such as "Mia Engineer" or "claude (AI agent)"."""
    wanted = set(refs)
    user_ids = {int(ref.removeprefix("user:")) for ref in wanted if ref.startswith("user:")}
    rows = session.execute(select(User.id, User.name).where(User.id.in_(user_ids)))
    names = {f"user:{user_id}": name for user_id, name in rows}
    for ref in wanted - names.keys():
        kind, _, name = ref.partition(":")
        names[ref] = f"{name} ({TOKEN_KINDS[kind]})" if kind in TOKEN_KINDS else ref
    return names
