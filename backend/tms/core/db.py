from collections.abc import Generator, Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from typing import Any, ClassVar, cast

import psycopg
from psycopg import sql
from sqlalchemy import DateTime, Engine, MetaData, Select, Text, create_engine, func
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from tms.core.errors import Conflict


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map: ClassVar[dict[Any, Any]] = {str: Text, datetime: DateTime(timezone=True)}


class CreatedAt:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Database:
    def __init__(self, url: str) -> None:
        # Small pool: Neon's free tier has few connections. Pre-ping replaces
        # connections that Neon dropped while it was suspended.
        self.engine: Engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
            hide_parameters=True,
            connect_args={"connect_timeout": 15},
        )
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """One unit of work: commits when the block ends, rolls back if it raises.

        Services only flush. The caller that opened the transaction commits, so
        a change and its audit row are saved together or not at all.
        """
        with self._sessions() as session, session.begin():
            yield session


def flush_or_conflict(
    session: Session, constraint: str, message: str, *, field: str | None = None
) -> None:
    """Flush, turning a violation of `constraint` into a 409.

    The database decides, so two requests at the same moment cannot both pass
    a check made in Python.
    """
    try:
        session.flush()
    except IntegrityError as exc:
        cause = exc.orig
        if isinstance(cause, psycopg.Error) and cause.diag.constraint_name == constraint:
            raise Conflict(message, field=field) from exc
        raise


@contextmanager
def stream(
    session: Session, query: Select[*tuple[Any, ...]]
) -> Iterator[Iterator[tuple[Any, ...]]]:
    """The rows of one statement, each read when it is needed.

    Other results are in memory as a whole. The connection is busy until the block ends,
    so the next statement comes after it. An error in the block ends the statement too:
    left open, it would hold the connection, and the rollback would wait for it forever.

    Only for parameters that the driver takes as they are, such as numbers, texts and
    lists of them.
    """
    connection = session.connection()
    compiled = query.compile(dialect=connection.dialect)
    raw = connection.connection.driver_connection
    if not isinstance(raw, psycopg.Connection):
        raise TypeError("This needs a psycopg connection")
    with raw.cursor() as cursor:
        # The driver calls it an iterator, but only a generator can be closed.
        rows = cast(Generator[tuple[Any, ...]], cursor.stream(str(compiled), compiled.params))
        with closing(rows):
            yield rows


def create_database(url: str, *, replace: bool = False) -> bool:
    """Create the database named in `url`. Returns False if it was already there."""
    parsed = make_url(url)
    name = sql.Identifier(parsed.database or "")
    admin = parsed.set(drivername="postgresql", database="postgres")
    with psycopg.connect(admin.render_as_string(hide_password=False), autocommit=True) as conn:
        if replace:
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        query = "SELECT 1 FROM pg_database WHERE datname = %s"
        if conn.execute(query, [parsed.database]).fetchone():
            return False
        conn.execute(sql.SQL("CREATE DATABASE {}").format(name))
        return True
