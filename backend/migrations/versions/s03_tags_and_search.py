"""Tags and search

Revision ID: s03
Revises: s02
"""

import unicodedata
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "s03"
down_revision = "s02"
branch_labels = None
depends_on = None

SEARCH_VECTOR = (
    "setweight(to_tsvector('simple'::regconfig, "
    "(translate(lower(key_code), '-'::text, ' '::text) || ' '::text) || search_title), "
    "'A'::\"char\") || "
    "setweight(to_tsvector('simple'::regconfig, search_body), 'B'::\"char\")"
)


def plain_words(text: str) -> str:
    """As in tms/core/words.py when this was written. A migration never changes afterwards."""
    bare = "".join(c for c in unicodedata.normalize("NFKD", text) if not "\u0300" <= c <= "\u036f")
    small = unicodedata.normalize("NFC", bare.casefold())
    return " ".join("".join(c if c.isalnum() else " " for c in small).split())


def search_columns(title: str, preconditions: str, steps: list[dict[str, Any]]) -> dict[str, str]:
    body = [
        preconditions,
        *(step[part] for step in steps for part in ("action", "data", "expected")),
    ]
    return {
        "search_title": plain_words(title),
        "search_body": plain_words("\n".join(body))[:100_000],
    }


def fill_search_columns() -> None:
    connection = op.get_bind()
    last = 0
    while True:
        cases = connection.execute(
            sa.text(
                "SELECT c.id, v.title, v.preconditions, v.steps_json FROM test_cases c"
                " JOIN test_case_versions v"
                " ON v.test_case_id = c.id AND v.version = c.current_version"
                " WHERE c.id > :last ORDER BY c.id LIMIT 500"
            ),
            {"last": last},
        ).all()
        if not cases:
            return
        connection.execute(
            sa.text(
                "UPDATE test_cases SET search_title = :search_title, search_body = :search_body"
                " WHERE id = :id"
            ),
            [{"id": case_id, **search_columns(*content)} for case_id, *content in cases],
        )
        last = cases[-1].id


def upgrade() -> None:
    # A trusted extension: the owner of the database may create it, also on Neon.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "tags",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tags"),
        sa.UniqueConstraint("project_id", "name", name="uq_tags_project_id_name"),
        sa.UniqueConstraint("project_id", "id", name="uq_tags_project_id_id"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_tags_project_id_projects"
        ),
    )
    op.create_table(
        "test_case_tags",
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("test_case_id", sa.BigInteger, nullable=False),
        sa.Column("tag_id", sa.BigInteger, nullable=False),
        sa.PrimaryKeyConstraint("test_case_id", "tag_id", name="pk_test_case_tags"),
        sa.ForeignKeyConstraint(
            ["project_id", "test_case_id"],
            ["test_cases.project_id", "test_cases.id"],
            name="fk_test_case_tags_project_id_test_case_id_test_cases",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "tag_id"],
            ["tags.project_id", "tags.id"],
            name="fk_test_case_tags_project_id_tag_id_tags",
        ),
    )
    op.create_index(
        "ix_test_case_tags_tag_id_test_case_id", "test_case_tags", ["tag_id", "test_case_id"]
    )

    op.add_column("test_cases", sa.Column("search_title", sa.Text))
    op.add_column("test_cases", sa.Column("search_body", sa.Text))
    fill_search_columns()
    op.alter_column("test_cases", "search_title", nullable=False)
    op.alter_column("test_cases", "search_body", nullable=False)
    op.add_column(
        "test_cases",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR,
            sa.Computed(SEARCH_VECTOR, persisted=True),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_test_cases_search_vector",
        "test_cases",
        ["search_vector"],
        postgresql_using="gin",
        postgresql_with={"fastupdate": "off"},
    )
    for column in ("search_title", "key_code"):
        op.create_index(
            f"ix_test_cases_{column}",
            "test_cases",
            [column],
            postgresql_using="gin",
            postgresql_ops={column: "gin_trgm_ops"},
            postgresql_with={"fastupdate": "off"},
        )


def downgrade() -> None:
    for column in ("key_code", "search_title", "search_vector"):
        op.drop_index(f"ix_test_cases_{column}", "test_cases")
    for column in ("search_vector", "search_body", "search_title"):
        op.drop_column("test_cases", column)
    op.drop_table("test_case_tags")
    op.drop_table("tags")
    # pg_trgm stays: it may have been there before, belong to another role, or be in use elsewhere.
