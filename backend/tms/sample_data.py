"""Fill a local database with sample data, or clear it. Used by the command line only."""

from dataclasses import dataclass
from ipaddress import ip_address

from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from tms.access import Principal, Role, UserPrincipal
from tms.core.db import Base
from tms.core.errors import Conflict, Forbidden
from tms.features.accounts import service as accounts
from tms.features.accounts.models import User
from tms.features.accounts.schemas import UserCreate
from tms.features.cases import service as cases
from tms.features.cases.models import TestCase
from tms.features.projects import service as projects
from tms.features.projects.models import Project, ProjectMember
from tms.sample_cases import CASES

USERS = {
    "ana@example.com": "Ana Admin",
    "leo@example.com": "Leo Lead",
    "mia@example.com": "Mia Engineer",
    "sam@example.com": "Sam Viewer",
    "olga@example.com": "Olga Outsider",
}


@dataclass(frozen=True)
class SampleProject:
    slug: str
    name: str
    admin: str
    members: dict[str, Role]


PROJECTS = [
    SampleProject(
        slug="web-shop",
        name="Web shop",
        admin="ana@example.com",
        members={
            "leo@example.com": Role.QA_LEAD,
            "mia@example.com": Role.QA_ENGINEER,
            "sam@example.com": Role.VIEWER,
        },
    ),
    # The same people with other roles, to see what changes between projects.
    SampleProject(
        slug="mobile-app",
        name="Mobile app",
        admin="leo@example.com",
        members={"ana@example.com": Role.VIEWER, "mia@example.com": Role.QA_LEAD},
    ),
]


def require_local(url: str) -> None:
    """Refuse any database that is not on this machine, such as the one on Neon."""
    parsed = make_url(url)
    # `?host=` in the URL wins over the usual place.
    hosts = [parsed.host, *(parsed.query.get(key) for key in ("host", "hostaddr"))]
    given = [host for host in hosts if host is not None]
    if not given or any(host not in ("localhost", "127.0.0.1", "::1") for host in given):
        raise Forbidden("This only works on a database on this machine. Check DATABASE_URL.")


def server_address(session: Session) -> str:
    """The address the open connection really goes to."""
    connection = session.connection().connection.driver_connection
    return str(connection.info.hostaddr) if connection else ""


def require_local_connection(session: Session) -> None:
    """The URL is not the last word: PGHOSTADDR sends "localhost" somewhere else.

    Nothing here can see a tunnel that forwards a local port to another machine.
    """
    try:
        local = ip_address(server_address(session)).is_loopback
    except ValueError:
        local = False
    if not local:
        raise Forbidden("This connection leads to another machine. Nothing was changed.")


def database_name(session: Session) -> str:
    return session.scalar(text("SELECT current_database()")) or ""


def count_rows(session: Session) -> dict[str, int]:
    return {
        table.name: session.scalar(select(func.count()).select_from(table)) or 0
        for table in Base.metadata.sorted_tables
    }


def clear(session: Session, superadmin: UserCreate) -> None:
    """Delete everything, then create the superadmin again so someone can sign in.

    Ids go on counting. Starting them again would let a browser that is still
    signed in continue as whoever gets the old user's id.
    """
    quote = session.get_bind().dialect.identifier_preparer.format_table
    tables = ", ".join(quote(table) for table in Base.metadata.sorted_tables)
    session.execute(text(f"TRUNCATE {tables} CONTINUE IDENTITY CASCADE"))
    _create_superadmin(session, superadmin)


def seed(session: Session, superadmin: UserCreate) -> list[str]:
    """Add the sample data that is missing and return what was added.

    It goes through the services, so it obeys their rules and is audited. The
    sample users get the superadmin's password.
    """
    added: list[str] = []
    root = _find_user(session, superadmin.email)
    if root is None:
        root = _create_superadmin(session, superadmin)
        added.append(f"superadmin {root.email}")
    if not root.is_superadmin:
        raise Conflict(f"{root.email} exists but is not a superadmin. Change SUPERADMIN_EMAIL.")
    caller = UserPrincipal(root)

    users: dict[str, User] = {}
    for email, name in USERS.items():
        user = _find_user(session, email)
        if user is None:
            password = superadmin.password
            user = accounts.create_user(session, caller, email=email, name=name, password=password)
            added.append(f"user {email}")
        users[email] = user

    for sample in PROJECTS:
        if session.scalar(select(Project.id).where(Project.slug == sample.slug)):
            continue
        project = projects.create_project(
            session, caller, name=sample.name, slug=sample.slug
        ).project
        # The superadmin is a member already, and may be one of these people.
        if sample.admin != root.email:
            projects.add_member(session, caller, project.id, email=sample.admin, role=Role.ADMIN)
        admin = UserPrincipal(users[sample.admin])
        for email, role in sample.members.items():
            if email != root.email:
                projects.add_member(session, admin, project.id, email=email, role=role)
        # One token in use and one revoked. Nobody sees the tokens themselves.
        projects.create_token(
            session, admin, project.id, name="gitlab-ci", kind="ci", role=Role.QA_ENGINEER
        )
        old, _, _ = projects.create_token(
            session, admin, project.id, name="old-agent", kind="agent", role=Role.VIEWER
        )
        projects.revoke_token(session, admin, project.id, old.id)
        added.append(f"project {sample.name}")

    for sample in PROJECTS:
        if count := _seed_cases(session, sample.slug):
            added.append(f"{count} test cases in {sample.name}")
    return added


def _seed_cases(session: Session, slug: str) -> int:
    """Fill a sample project that has no cases, also one from before there were any."""
    project_id = session.scalars(select(Project.id).where(Project.slug == slug)).one()
    if session.scalar(select(TestCase.id).where(TestCase.project_id == project_id).limit(1)):
        return 0
    people = _people_who_write(session, project_id)
    if not people:
        return 0

    def person(email: str) -> Principal:
        # The members may have changed since the project was made.
        return people.get(email) or next(iter(people.values()))

    for sample in CASES[slug]:
        author = person(sample.author)
        case = cases.create_case(session, author, project_id, sample.data)
        for email, edit in sample.edits:
            cases.update_case(session, person(email), project_id, case.key, edit)
        if sample.archived:
            cases.archive_case(session, author, project_id, case.key)
    return len(CASES[slug])


def _people_who_write(session: Session, project_id: int) -> dict[str, Principal]:
    """The members who may write test cases, by email. Admins come first."""
    rows = session.execute(
        select(User, ProjectMember.role)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id)
        .order_by(User.id)
    )
    writers = [(user, Role(role)) for user, role in rows if Role(role).includes(Role.QA_ENGINEER)]
    writers.sort(key=lambda writer: writer[1] is not Role.ADMIN)
    return {user.email: UserPrincipal(user) for user, _ in writers}


def _find_user(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == accounts.normalize_email(email)))


def _create_superadmin(session: Session, data: UserCreate) -> User:
    return accounts.create_superadmin(
        session, email=data.email, name=data.name, password=data.password
    )
