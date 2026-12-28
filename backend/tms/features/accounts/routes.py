from fastapi import APIRouter, Response

from tms.access import require_user
from tms.api import PrincipalDep, SessionDep, SettingsDep
from tms.features.accounts import service
from tms.features.accounts.models import User
from tms.features.accounts.schemas import LoginIn, LoginOut, UserCreate, UserOut

router = APIRouter(tags=["accounts"])


@router.post("/auth/login")
def login(
    body: LoginIn, session: SessionDep, settings: SettingsDep, response: Response
) -> LoginOut:
    user, token, expires_at = service.sign_in(session, settings, body.email, body.password)
    response.headers["Cache-Control"] = "no-store"
    return LoginOut(access_token=token, expires_at=expires_at, user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut)
def me(principal: PrincipalDep) -> User:
    return require_user(principal)


@router.get("/users", response_model=list[UserOut])
def list_users(session: SessionDep, principal: PrincipalDep) -> list[User]:
    return service.list_users(session, principal)


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, session: SessionDep, principal: PrincipalDep) -> User:
    return service.create_user(
        session, principal, email=body.email, name=body.name, password=body.password
    )
