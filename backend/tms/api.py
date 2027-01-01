"""What API routes need: the settings, a transaction and the caller."""

from collections.abc import Iterator
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from tms.access import API_TOKEN_PREFIX, Principal, authenticate_token
from tms.core.config import Settings
from tms.core.db import Database
from tms.core.errors import Unauthorized
from tms.features.accounts.service import authenticate_user


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_session(request: Request) -> Iterator[Session]:
    database: Database = request.app.state.database
    with database.transaction() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
# scope="function" commits before the response is sent. With the default scope a
# client could be told "created" and the commit could still fail afterwards.
SessionDep = Annotated[Session, Depends(get_session, scope="function")]

_bearer = HTTPBearer(auto_error=False, description="A sign-in token or a project API token")


def get_principal(
    session: SessionDep,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    return find_principal(session, settings, credentials.credentials if credentials else "")


def find_principal(session: Session, settings: Settings, token: str) -> Principal:
    if not token:
        raise Unauthorized("Sign in first.")
    if token.startswith(API_TOKEN_PREFIX):
        return authenticate_token(session, token)
    return authenticate_user(session, settings, token)


PrincipalDep = Annotated[Principal, Depends(get_principal)]
