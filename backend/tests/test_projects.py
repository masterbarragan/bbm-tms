import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, text

from tests.conftest import World
from tms.access import Role
from tms.features.projects.models import ProjectMember

TOKEN = {"name": "gitlab", "kind": "ci", "role": "qa_engineer"}


def test_superadmin_creates_a_project_and_becomes_its_admin(world: World) -> None:
    root = world.user("root", superadmin=True)
    headers = world.login("root")
    body = {"name": "Web shop", "slug": "web-shop"}
    created = world.client.post("/api/v1/projects", json=body, headers=headers)
    assert created.status_code == 201
    project = created.json()
    assert project == {"id": project["id"], "name": "Web shop", "slug": "web-shop", "role": "admin"}
    assert world.client.get("/api/v1/projects", headers=headers).json() == [project]
    assert [(r.actor_ref, r.action, r.project_id) for r in world.audit()] == [
        (f"user:{root}", "project.create", project["id"]),
        (f"user:{root}", "member.add", project["id"]),
    ]
    assert world.client.post("/api/v1/projects", json=body, headers=headers).status_code == 409
    assert len(world.audit()) == 2


@pytest.mark.parametrize("role", list(Role))
def test_what_each_role_can_do(world: World, role: Role) -> None:
    """The permission table of this slice, for a member with `role`."""
    project = world.project("web", ana=role, boss=Role.ADMIN, bob=Role.VIEWER)
    world.user("new")
    bob = world.client.get(
        f"/api/v1/projects/{project}/members", headers=world.login("boss")
    ).json()
    bob_id = next(member["user_id"] for member in bob if member["name"] == "Bob")
    token = world.client.post(
        f"/api/v1/projects/{project}/tokens", json=TOKEN, headers=world.login("boss")
    ).json()
    before = len(world.audit())
    base = f"/api/v1/projects/{project}"
    everyone = [("GET", base, None, 200), ("GET", f"{base}/members", None, 200)]
    admins = [
        ("GET", f"{base}/tokens", None, 200),
        ("POST", f"{base}/tokens", TOKEN | {"name": "second"}, 201),
        ("DELETE", f"{base}/tokens/{token['id']}", None, 204),
        ("POST", f"{base}/members", {"email": "new@example.com", "role": "viewer"}, 201),
        ("PATCH", f"{base}/members/{bob_id}", {"role": "qa_lead"}, 200),
        ("DELETE", f"{base}/members/{bob_id}", None, 204),
    ]
    headers = world.login("ana")
    for method, url, body, status in everyone:
        assert world.client.request(method, url, json=body, headers=headers).status_code == status
    for method, url, body, status in admins:
        response = world.client.request(method, url, json=body, headers=headers)
        assert response.status_code == (status if role is Role.ADMIN else 403), (method, url)
    # Creating projects is for superadmins, whatever the role in a project.
    create = world.client.post(
        "/api/v1/projects", json={"name": "Mine", "slug": "mine"}, headers=headers
    )
    assert create.status_code == 403
    assert len(world.audit()) - before == (5 if role is Role.ADMIN else 0)


@pytest.mark.parametrize("superadmin", [False, True])
def test_outsiders_cannot_read_or_change_anything(world: World, superadmin: bool) -> None:
    project = world.project("web", boss=Role.ADMIN)
    world.user("eve", superadmin=superadmin)
    world.project("other", eve=Role.ADMIN)
    headers = world.login("eve")
    base = f"/api/v1/projects/{project}"
    calls = [
        ("GET", base, None),
        ("GET", f"{base}/members", None),
        ("POST", f"{base}/members", {"email": "eve@example.com", "role": "admin"}),
        ("PATCH", f"{base}/members/1", {"role": "viewer"}),
        ("DELETE", f"{base}/members/1", None),
        ("GET", f"{base}/tokens", None),
        ("POST", f"{base}/tokens", TOKEN),
        ("DELETE", f"{base}/tokens/1", None),
    ]
    missing = world.client.get("/api/v1/projects/999", headers=headers).json()
    for method, url, body in calls:
        response = world.client.request(method, url, json=body, headers=headers)
        assert response.status_code == 404, (method, url)
        assert response.json() == missing, "must look the same as a project that does not exist"
    listed = world.client.get("/api/v1/projects", headers=headers).json()
    assert [p["slug"] for p in listed] == ["other"]
    assert world.audit() == []


def test_member_and_token_ids_do_not_reach_across_projects(world: World) -> None:
    web = world.project("web", boss=Role.ADMIN, bob=Role.VIEWER)
    other = world.project("other", eve=Role.ADMIN)
    token = world.client.post(
        f"/api/v1/projects/{web}/tokens", json=TOKEN, headers=world.login("boss")
    ).json()
    headers = world.login("eve")
    base = f"/api/v1/projects/{other}"
    members = world.client.get(f"/api/v1/projects/{web}/members", headers=world.login("boss"))
    for member in members.json():
        url = f"{base}/members/{member['user_id']}"
        assert world.client.delete(url, headers=headers).status_code == 404
        assert world.client.patch(url, json={"role": "viewer"}, headers=headers).status_code == 404
    revoke = world.client.delete(f"{base}/tokens/{token['id']}", headers=headers)
    assert revoke.status_code == 404
    still = world.client.get(
        f"/api/v1/projects/{web}", headers={"Authorization": f"Bearer {token['token']}"}
    )
    assert still.status_code == 200


def test_member_changes_are_audited(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    bob = world.user("bob")
    headers = world.login("boss")
    base = f"/api/v1/projects/{project}/members"
    add = {"email": "BOB@example.com", "role": "viewer"}
    assert world.client.post(base, json=add, headers=headers).status_code == 201
    assert world.client.post(base, json=add, headers=headers).status_code == 409
    for _ in range(2):  # Repeating the same role change records nothing new.
        change = world.client.patch(f"{base}/{bob}", json={"role": "qa_lead"}, headers=headers)
        assert change.json()["role"] == "qa_lead"
    assert world.client.delete(f"{base}/{bob}", headers=headers).status_code == 204
    assert world.client.delete(f"{base}/{bob}", headers=headers).status_code == 404
    rows = world.audit()
    assert {(r.actor_ref, r.project_id, r.entity_id) for r in rows} == {
        ("user:1", project, str(bob))
    }
    assert [(r.action, r.changes_json) for r in rows] == [
        ("member.add", {"role": "viewer"}),
        ("member.change_role", {"role": {"from": "viewer", "to": "qa_lead"}}),
        ("member.remove", {"role": "qa_lead"}),
    ]


def test_adding_an_unknown_email_explains_what_to_do(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    response = world.client.post(
        f"/api/v1/projects/{project}/members",
        json={"email": "ghost@example.com", "role": "viewer"},
        headers=world.login("boss"),
    )
    assert response.status_code == 404
    assert "superadmin" in response.json()["error"]["message"]


def test_the_last_admin_cannot_leave(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN, bob=Role.QA_LEAD)
    headers = world.login("boss")
    url = f"/api/v1/projects/{project}/members/1"
    assert world.client.delete(url, headers=headers).status_code == 409
    assert world.client.patch(url, json={"role": "viewer"}, headers=headers).status_code == 409
    assert world.audit() == []


def test_an_admin_of_another_project_does_not_count_as_one_here(world: World) -> None:
    world.project("other", eve=Role.ADMIN)
    project = world.project("web", boss=Role.ADMIN)
    headers = world.login("boss")
    [boss] = world.client.get(f"/api/v1/projects/{project}/members", headers=headers).json()
    url = f"/api/v1/projects/{project}/members/{boss['user_id']}"
    assert world.client.delete(url, headers=headers).status_code == 409


def test_tokens_are_listed_per_project_with_their_creator(world: World) -> None:
    web = world.project("web", boss=Role.ADMIN, zoe=Role.ADMIN)
    other = world.project("other", eve=Role.ADMIN)
    secrets = {}
    for project, who, name in ((web, "zoe", "web-ci"), (other, "eve", "other-ci")):
        url = f"/api/v1/projects/{project}/tokens"
        created = world.client.post(url, json=TOKEN | {"name": name}, headers=world.login(who))
        assert created.json()["created_by"] == who.title()
        secrets[name] = created.json()["token"]
    headers = world.login("boss")
    base = f"/api/v1/projects/{web}"
    members = world.client.get(f"{base}/members", headers=headers).json()
    zoe = next(m["user_id"] for m in members if m["name"] == "Zoe")
    assert world.client.delete(f"{base}/members/{zoe}", headers=headers).status_code == 204
    # Still listed, named and working after its creator left: CI depends on it.
    listed = world.client.get(f"{base}/tokens", headers=headers).json()
    assert [(t["name"], t["created_by"], t["revoked_at"]) for t in listed] == [
        ("web-ci", "Zoe", None)
    ]
    as_token = {"Authorization": f"Bearer {secrets['web-ci']}"}
    assert world.client.get(base, headers=as_token).status_code == 200


def test_two_admins_demoting_each_other_leave_one_admin(world: World) -> None:
    for round_number in range(5):
        slug = f"p{round_number}"
        project = world.project(slug, ana=Role.ADMIN, bob=Role.ADMIN)
        ana, bob = world.login("ana"), world.login("bob")
        base = f"/api/v1/projects/{project}/members"
        ids = {m["name"]: m["user_id"] for m in world.client.get(base, headers=ana).json()}
        with ThreadPoolExecutor(2) as pool:
            results = [
                pool.submit(
                    world.client.patch,
                    f"{base}/{ids[target]}",
                    json={"role": "viewer"},
                    headers=headers,
                )
                for target, headers in (("Bob", ana), ("Ana", bob))
            ]
        assert sorted(r.result().status_code for r in results) == [200, 403]
        with world.database.transaction() as session:
            admins = session.scalars(
                select(ProjectMember.user_id).where(
                    ProjectMember.project_id == project, ProjectMember.role == "admin"
                )
            ).all()
        assert len(admins) == 1


def test_token_is_shown_once_and_only_its_hash_is_stored(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    headers = world.login("boss")
    base = f"/api/v1/projects/{project}/tokens"
    response = world.client.post(base, json=TOKEN, headers=headers)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    token = response.json()["token"]
    assert token not in world.client.get(base, headers=headers).text
    # Look for the token in every column of every table, not only the obvious one.
    with world.database.transaction() as session:
        stored = session.execute(text("SELECT t::text FROM project_api_tokens t")).scalar_one()
        audited = session.execute(
            text("SELECT string_agg(a::text, ' ') FROM audit_logs a")
        ).scalar_one()
    assert hashlib.sha256(token.encode()).hexdigest() in stored
    assert token not in stored
    assert token not in audited


def test_revoked_token_stops_working_on_the_api(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    headers = world.login("boss")
    base = f"/api/v1/projects/{project}"
    created = world.client.post(f"{base}/tokens", json=TOKEN, headers=headers).json()
    as_token = {"Authorization": f"Bearer {created['token']}"}
    assert world.client.get(base, headers=as_token).json()["role"] == "qa_engineer"
    for _ in range(2):  # Revoking twice is fine and is recorded once.
        revoked = world.client.delete(f"{base}/tokens/{created['id']}", headers=headers)
        assert revoked.status_code == 204
    assert world.client.get(base, headers=as_token).status_code == 401
    assert [r.action for r in world.audit()] == ["token.create", "token.revoke"]
    [listed] = world.client.get(f"{base}/tokens", headers=headers).json()
    assert listed["revoked_at"] is not None
    # The name stays taken, so the audit log is never ambiguous.
    assert world.client.post(f"{base}/tokens", json=TOKEN, headers=headers).status_code == 409


def test_token_reaches_only_its_own_project_and_no_admin_routes(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    other = world.project("other", boss=Role.ADMIN)
    base = f"/api/v1/projects/{project}"
    created = world.client.post(
        f"{base}/tokens", json=TOKEN | {"role": "qa_lead"}, headers=world.login("boss")
    ).json()
    headers = {"Authorization": f"Bearer {created['token']}"}
    get = world.client.get
    assert [p["id"] for p in get("/api/v1/projects", headers=headers).json()] == [project]
    assert get(f"{base}/members", headers=headers).status_code == 200
    assert get(f"/api/v1/projects/{other}", headers=headers).status_code == 404
    assert get(f"/api/v1/projects/{other}/members", headers=headers).status_code == 404
    for path in (f"{base}/tokens", "/api/v1/users", "/api/v1/auth/me"):
        assert get(path, headers=headers).status_code == 403, path
    project_body = {"name": "Mine", "slug": "mine"}
    create = world.client.post("/api/v1/projects", json=project_body, headers=headers)
    assert create.status_code == 403


def test_a_token_cannot_be_an_admin(world: World) -> None:
    project = world.project("web", boss=Role.ADMIN)
    response = world.client.post(
        f"/api/v1/projects/{project}/tokens",
        json=TOKEN | {"role": "admin"},
        headers=world.login("boss"),
    )
    assert response.status_code == 422
