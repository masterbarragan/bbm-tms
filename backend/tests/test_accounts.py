from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select

from tests.conftest import PASSWORD, World
from tms.access import Role
from tms.core.config import Settings
from tms.features.accounts.models import User
from tms.features.accounts.service import create_superadmin

NEW_USER = {"email": "New.Person@Example.com", "name": "New Person", "password": "a long password"}


def test_sign_in_and_read_own_account(world: World) -> None:
    world.user("ana")
    response = world.client.post(
        "/api/v1/auth/login", json={"email": " ANA@example.com ", "password": PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert response.headers["cache-control"] == "no-store"
    assert datetime.fromisoformat(body["expires_at"]) > datetime.now(UTC) + timedelta(minutes=59)
    me = world.client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.json() == body["user"]
    assert me.json() == {
        "id": 1,
        "email": "ana@example.com",
        "name": "Ana",
        "is_superadmin": False,
    }


@pytest.mark.parametrize("email", ["ana@example.com", "nobody@example.com"])
def test_wrong_password_and_unknown_email_look_the_same(world: World, email: str) -> None:
    world.user("ana")
    response = world.client.post("/api/v1/auth/login", json={"email": email, "password": "wrong"})
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Wrong email or password."


def _token(secret: str, **claims: object) -> str:
    return jwt.encode(claims, secret, algorithm="HS256")


def test_bad_bearer_tokens_are_refused(world: World, settings: Settings) -> None:
    user_id = str(world.user("ana"))
    secret = settings.auth_secret.get_secret_value()
    now = datetime.now(UTC)
    later = now + timedelta(hours=1)
    bad = {
        "expired": _token(secret, sub=user_id, exp=now - timedelta(seconds=1)),
        "other secret": _token("another-secret-of-at-least-32-characters", sub=user_id, exp=later),
        "no expiry": _token(secret, sub=user_id),
        "unknown user": _token(secret, sub="999", exp=later),
        "unsigned": jwt.encode({"sub": user_id, "exp": later}, "", algorithm="none"),
        "garbage": "garbage",
    }
    for reason, token in bad.items():
        response = world.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401, reason
        assert response.headers["www-authenticate"] == "Bearer"
    good = _token(secret, sub=user_id, exp=later)
    headers = {"Authorization": f"Bearer {good}"}
    assert world.client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert world.client.get("/api/v1/auth/me").status_code == 401


def test_superadmin_creates_a_user_who_can_sign_in(world: World) -> None:
    admin_id = world.user("root", superadmin=True)
    response = world.client.post("/api/v1/users", json=NEW_USER, headers=world.login("root"))
    assert response.status_code == 201
    created = response.json()
    assert created["email"] == "new.person@example.com"
    assert "password" not in response.text
    login = world.client.post(
        "/api/v1/auth/login",
        json={"email": created["email"], "password": NEW_USER["password"]},
    )
    assert login.status_code == 200
    with world.database.transaction() as session:
        stored = session.scalar(select(User.password_hash).where(User.id == created["id"]))
    assert stored is not None
    assert stored.startswith("$argon2id$")
    [row] = world.audit()
    assert (row.actor_ref, row.action, row.entity_id) == (
        f"user:{admin_id}",
        "user.create",
        str(created["id"]),
    )
    assert NEW_USER["password"] not in str(row.changes_json)


@pytest.mark.parametrize("role", list(Role))
def test_only_a_superadmin_can_create_or_list_users(world: World, role: Role) -> None:
    world.project("web", ana=role)
    headers = world.login("ana")
    assert world.client.post("/api/v1/users", json=NEW_USER, headers=headers).status_code == 403
    assert world.client.get("/api/v1/users", headers=headers).status_code == 403
    assert world.audit() == []


def test_repeating_a_user_creation_is_a_conflict(world: World) -> None:
    world.user("root", superadmin=True)
    headers = world.login("root")
    assert world.client.post("/api/v1/users", json=NEW_USER, headers=headers).status_code == 201
    again = world.client.post(
        "/api/v1/users", json=NEW_USER | {"email": "new.person@EXAMPLE.com"}, headers=headers
    )
    assert again.status_code == 409
    assert len(world.audit()) == 1


def test_validation_errors_name_the_field_and_never_echo_the_password(world: World) -> None:
    world.user("root", superadmin=True)
    response = world.client.post(
        "/api/v1/users",
        json={"email": "nope", "name": " ", "password": "hunter2"},
        headers=world.login("root"),
    )
    assert response.status_code == 422
    fields = {detail["field"] for detail in response.json()["error"]["details"]}
    assert fields == {"email", "name", "password"}
    assert "hunter2" not in response.text


def test_command_line_superadmin_is_audited(world: World) -> None:
    with world.database.transaction() as session:
        create_superadmin(session, email="First@Example.com", name="First", password=PASSWORD)
    assert world.client.get("/api/v1/users", headers=world.login("first")).status_code == 200
    [row] = world.audit()
    assert (row.actor_ref, row.action) == ("system:cli", "user.create")
