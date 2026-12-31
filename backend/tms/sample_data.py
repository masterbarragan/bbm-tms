"""Fill a local database with sample data, or clear it. Used by the command line only."""

from collections.abc import Iterator
from dataclasses import dataclass
from ipaddress import ip_address

from sqlalchemy import Text, cast, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from tms.access import Principal, Role, UserPrincipal
from tms.core.audit import AuditLog
from tms.core.db import Base
from tms.core.errors import Conflict, Forbidden
from tms.features.accounts import service as accounts
from tms.features.accounts.models import User
from tms.features.accounts.schemas import UserCreate
from tms.features.cases import service as cases
from tms.features.cases.models import TestCase, TestCaseVersion
from tms.features.cases.schemas import CaseUpdate, SharedStepUse
from tms.features.projects import service as projects
from tms.features.projects.models import Project, ProjectMember
from tms.features.reviews import service as reviews
from tms.features.reviews.schemas import ReviewSubmit
from tms.features.shared_steps import service as shared_steps
from tms.features.shared_steps.models import SharedStep
from tms.features.tags import service as tags
from tms.features.tags.schemas import BulkTags
from tms.sample_cases import CASES, SHARED_STEPS, SampleCase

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
        if count := _seed_shared_steps(session, sample.slug):
            steps_text = "1 shared step" if count == 1 else f"{count} shared steps"
            added.append(f"{steps_text} in {sample.name}")
        if count := _seed_cases(session, sample.slug):
            cases_text = "1 test case" if count == 1 else f"{count} test cases"
            added.append(f"{cases_text} in {sample.name}")
        if count := _seed_tags(session, sample.slug):
            added.append(f"tags on {count} test cases in {sample.name}")
    return added


def _seed_cases(session: Session, slug: str) -> int:
    """Add the sample cases that a sample project never had, also one from an earlier version.

    One that was deleted stays away, unless no case is left at all.
    """
    project_id = _project_id(session, slug)
    samples = CASES[slug]
    if _has_cases(session, project_id):
        had = _names_created(session, project_id, "test_case.create", "title")
        if not _is_sample(had, slug):
            return 0
        samples = [sample for sample in samples if sample.data.title not in had]
    shared = {
        name: SharedStepUse(shared_step_id=shared_id)
        for name, shared_id in session.execute(
            select(SharedStep.name, SharedStep.id).where(
                SharedStep.project_id == project_id, SharedStep.is_archived.is_(False)
            )
        )
    }
    # Someone may have archived or renamed a shared step.
    samples = [s for s in samples if s.starts_with is None or s.starts_with in shared]
    people = _people_who_write(session, project_id)
    if not people:
        return 0

    def person(email: str) -> Principal:
        # The members may have changed since the project was made.
        return people.get(email) or next(iter(people.values()))

    leads = _people_who_write(session, project_id, Role.QA_LEAD)

    for sample in samples:
        author = person(sample.author)
        data = sample.data
        if sample.starts_with is not None:
            data = data.model_copy(update={"steps": [shared[sample.starts_with], *data.steps]})
        case = cases.create_case(session, author, project_id, data)
        for email, edit in sample.edits:
            if isinstance(edit, CaseUpdate):
                cases.update_case(session, person(email), project_id, case.key, edit)
            elif isinstance(edit, ReviewSubmit):
                reviews.submit_review(session, person(email), project_id, case.key, edit)
            elif leads:
                lead = leads.get(email) or next(iter(leads.values()))
                about_this = edit.model_copy(update={"case_created_at": case.created_at})
                reviews.add_review(session, lead, project_id, case.key, about_this)
            else:
                break  # Nobody can decide, so it goes on waiting.
        if sample.archived:
            cases.archive_case(session, author, project_id, case.key)
    return len(samples)


def _seed_shared_steps(session: Session, slug: str) -> int:
    """Add the sample shared steps that a sample project never had."""
    project_id = _project_id(session, slug)
    if _has_cases(session, project_id) and not _is_sample(
        _names_created(session, project_id, "test_case.create", "title"), slug
    ):
        return 0
    people = _people_who_write(session, project_id)
    had = _names_created(session, project_id, "shared_step.create", "name") | set(
        session.scalars(select(SharedStep.name).where(SharedStep.project_id == project_id))
    )
    samples = [sample for sample in SHARED_STEPS[slug] if sample.data.name not in had]
    if not people:
        return 0
    for sample in samples:
        author = people.get(sample.author) or next(iter(people.values()))
        made = shared_steps.create_shared_step(session, author, project_id, sample.data)
        if sample.archived:
            shared_steps.set_archived(session, author, project_id, made.id, archived=True)
    return len(samples)


def _has_cases(session: Session, project_id: int) -> bool:
    found = select(TestCase.id).where(TestCase.project_id == project_id).limit(1)
    return session.scalar(found) is not None


def _is_sample(titles: set[str], slug: str) -> bool:
    """False for someone's own project that happens to have this name."""
    return not titles.isdisjoint(sample.data.title for sample in CASES[slug])


def _names_created(session: Session, project_id: int, action: str, name: str) -> set[str]:
    """The names that things had when they were made, also of those deleted since."""
    return set(
        session.scalars(
            select(AuditLog.changes_json[name].astext).where(
                AuditLog.project_id == project_id, AuditLog.action == action
            )
        )
    )


def _seed_tags(session: Session, slug: str) -> int:
    """Tag the sample cases from before there were tags.

    Cases that ever had a tag are left alone, so what a user removed stays away.
    """
    project_id = _project_id(session, slug)
    rows = session.execute(
        select(TestCase.key_code, TestCaseVersion.title)
        .join(TestCaseVersion, TestCaseVersion.test_case_id == TestCase.id)
        .where(
            TestCase.project_id == project_id,
            TestCase.is_archived.is_(False),
            TestCaseVersion.version == 1,
            ~select(AuditLog.id)
            .where(
                AuditLog.project_id == project_id,
                AuditLog.entity_type == "test_case",
                AuditLog.entity_id == cast(TestCase.id, Text),
                AuditLog.changes_json.has_key("tags"),
            )
            .exists(),
        )
        .order_by(TestCase.id)
    )
    untagged = {title: key for key, title in rows}
    people = _people_who_write(session, project_id)
    done = 0
    for key, sample in _with_keys(CASES[slug]):
        if people and sample.data.tags and untagged.get(sample.data.title) == key:
            author = people.get(sample.author) or next(iter(people.values()))
            change = BulkTags(keys=[key], add=sample.data.tags)
            done += tags.change_many(session, author, project_id, change).changed
    return done


def _with_keys(samples: list[SampleCase]) -> Iterator[tuple[str, SampleCase]]:
    """The key each sample case got in an empty project."""
    number = 0
    for sample in samples:
        number += sample.data.key is None
        yield sample.data.key or f"TC-{number}", sample


def _project_id(session: Session, slug: str) -> int:
    return session.scalars(select(Project.id).where(Project.slug == slug)).one()


def _people_who_write(
    session: Session, project_id: int, needed: Role = Role.QA_ENGINEER
) -> dict[str, Principal]:
    """The members who may write test cases, or who have the `needed` role, by email.
    Admins come first."""
    rows = session.execute(
        select(User, ProjectMember.role)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id)
        .order_by(User.id)
    )
    writers = [(user, Role(role)) for user, role in rows if Role(role).includes(needed)]
    writers.sort(key=lambda writer: writer[1] is not Role.ADMIN)
    return {user.email: UserPrincipal(user) for user, _ in writers}


def _find_user(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == accounts.normalize_email(email)))


def _create_superadmin(session: Session, data: UserCreate) -> User:
    return accounts.create_superadmin(
        session, email=data.email, name=data.name, password=data.password
    )
