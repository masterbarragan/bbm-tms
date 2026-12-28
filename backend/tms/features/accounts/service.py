from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from tms.access import Principal, UserPrincipal, require_superadmin
from tms.core import audit
from tms.core.config import Settings
from tms.core.db import flush_or_conflict
from tms.core.errors import Unauthorized
from tms.features.accounts.models import User
from tms.passwords import hash_password, verify_password

ALGORITHM = "HS256"
CLI_ACTOR = "system:cli"


def normalize_email(email: str) -> str:
    return email.strip().lower()


def sign_in(
    session: Session, settings: Settings, email: str, password: str
) -> tuple[User, str, datetime]:
    user = session.scalar(select(User).where(User.email == normalize_email(email)))
    # Nothing is written here. Give the connection back before the slow hash.
    session.commit()
    if not verify_password(user.password_hash if user else None, password) or user is None:
        raise Unauthorized("Wrong email or password.")
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.access_token_minutes)
    claims = {"sub": str(user.id), "iat": now, "exp": expires_at}
    token = jwt.encode(claims, settings.auth_secret.get_secret_value(), algorithm=ALGORITHM)
    return user, token, expires_at


def authenticate_user(session: Session, settings: Settings, token: str) -> UserPrincipal:
    try:
        claims = jwt.decode(
            token,
            settings.auth_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise Unauthorized("Your session has expired. Sign in again.") from exc
    user = session.get(User, user_id)
    if user is None:
        raise Unauthorized("Your session has expired. Sign in again.")
    return UserPrincipal(user)


def list_users(session: Session, principal: Principal) -> list[User]:
    require_superadmin(principal)
    return list(session.scalars(select(User).order_by(User.name, User.id)))


def create_user(
    session: Session, principal: Principal, *, email: str, name: str, password: str
) -> User:
    require_superadmin(principal)
    return _add_user(
        session, principal.actor_ref, email=email, name=name, password=password, superadmin=False
    )


def create_superadmin(session: Session, *, email: str, name: str, password: str) -> User:
    """Used by the command line only: there is no one signed in to do it yet."""
    return _add_user(session, CLI_ACTOR, email=email, name=name, password=password, superadmin=True)


def _add_user(
    session: Session, actor_ref: str, *, email: str, name: str, password: str, superadmin: bool
) -> User:
    user = User(
        email=normalize_email(email),
        name=name,
        password_hash=hash_password(password),
        is_superadmin=superadmin,
    )
    session.add(user)
    flush_or_conflict(session, "uq_users_email", "A user with this email already exists.")
    audit.record(
        session,
        actor_ref=actor_ref,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        changes={"email": user.email, "name": user.name, "is_superadmin": superadmin},
    )
    return user
