"""Command line: python -m tms serve | create-db | create-superadmin | seed | clear"""

import argparse
import sys
from collections.abc import Iterator
from contextlib import contextmanager

import uvicorn
from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from tms import sample_data
from tms.core.config import REPO_ROOT, get_settings
from tms.core.db import Database, create_database
from tms.core.errors import AppError
from tms.core.registry import import_models
from tms.features.accounts.schemas import UserCreate
from tms.features.accounts.service import create_superadmin


class SuperadminSettings(BaseSettings):
    """Kept apart from the server settings so the running API never holds them."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_prefix="SUPERADMIN_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    email: str
    name: str
    password: SecretStr


def serve(host: str, reload: bool) -> None:
    uvicorn.run(
        "tms.main:create_app",
        factory=True,
        host=host,
        port=get_settings().backend_port,
        reload=reload,
        reload_dirs=[str(REPO_ROOT / "backend" / "tms")] if reload else None,
    )


def superadmin_from_settings() -> UserCreate:
    try:
        given = SuperadminSettings()
        return UserCreate(
            email=given.email, name=given.name, password=given.password.get_secret_value()
        )
    except ValidationError as exc:
        problems = "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors(include_input=False))
        sys.exit(f"Check SUPERADMIN_EMAIL, SUPERADMIN_NAME and SUPERADMIN_PASSWORD. {problems}")


@contextmanager
def open_database() -> Iterator[Database]:
    import_models()
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        database.engine.dispose()


def add_superadmin() -> None:
    data = superadmin_from_settings()
    with open_database() as database, database.transaction() as session:
        user = create_superadmin(session, email=data.email, name=data.name, password=data.password)
    print(f"Created superadmin {user.email}")


def seed() -> None:
    sample_data.require_local(get_settings().database_url)
    data = superadmin_from_settings()
    with open_database() as database, database.transaction() as session:
        sample_data.require_local_connection(session)
        added = sample_data.seed(session, data)
    print("\n".join(f"Added {item}" for item in added) or "The sample data is already there.")
    print("Every sample user signs in with SUPERADMIN_PASSWORD from .env.")


def clear(confirmation: str | None) -> None:
    """Deletes only if `confirmation`, or what the user types, is the database's name."""
    sample_data.require_local(get_settings().database_url)
    data = superadmin_from_settings()
    with open_database() as database:
        with database.transaction() as session:
            sample_data.require_local_connection(session)
            name = sample_data.database_name(session)
            counts = sample_data.count_rows(session)
        print(f"Everything in the database {name} will be deleted:")
        print("\n".join(f"  {table}: {count}" for table, count in counts.items()))
        print(f"Only the superadmin {data.email} is created again. This cannot be undone.")
        if confirmation is None:
            try:
                confirmation = input("Type the name of the database to go ahead: ")
            except EOFError:  # Nobody is there to answer.
                sys.exit(f"\nNothing was deleted. Add --confirm {name} to go ahead.")
        if confirmation.strip() != name:
            sys.exit("That is not the name of the database. Nothing was deleted.")
        with database.transaction() as session:
            # Checked again, because this may be another connection.
            sample_data.require_local_connection(session)
            sample_data.clear(session, data)
        print("The database is clear.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m tms")
    commands = parser.add_subparsers(dest="command", required=True)
    serve_parser = commands.add_parser("serve", help="run the API and MCP server")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--reload", action="store_true", help="restart when code changes")
    commands.add_parser("create-db", help="create the database in DATABASE_URL if it is missing")
    commands.add_parser(
        "create-superadmin", help="create a superadmin from the SUPERADMIN_* settings"
    )
    commands.add_parser(
        "seed", help="add sample users, projects, tokens and test cases (local only)"
    )
    clear_parser = commands.add_parser("clear", help="delete all data (local only)")
    clear_parser.add_argument("--confirm", metavar="NAME", help="database name, to not be asked")
    args = parser.parse_args()

    try:
        run(args)
    except AppError as exc:
        sys.exit(exc.message)


def run(args: argparse.Namespace) -> None:
    if args.command == "serve":
        serve(args.host, args.reload)
    elif args.command == "create-db":
        created = create_database(get_settings().database_url)
        print("Database created" if created else "Database already exists")
    elif args.command == "seed":
        seed()
    elif args.command == "clear":
        clear(args.confirm)
    else:
        add_superadmin()


if __name__ == "__main__":
    main()
