"""Test cases and versions

Revision ID: s02
Revises: s01
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "s02"
down_revision = "s01"
branch_labels = None
depends_on = None


def now_column(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("last_case_number", sa.BigInteger, server_default="0", nullable=False),
    )
    op.create_table(
        "test_cases",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("key_code", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("priority", sa.Text, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("is_archived", sa.Boolean, nullable=False),
        sa.Column("current_version", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("created_by_ref", sa.Text, nullable=False),
        now_column("created_at"),
        sa.Column("updated_by_ref", sa.Text, nullable=False),
        now_column("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_test_cases"),
        sa.UniqueConstraint("project_id", "key_code", name="uq_test_cases_project_id_key_code"),
        sa.UniqueConstraint("project_id", "id", name="uq_test_cases_project_id_id"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_test_cases_project_id_projects"
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'critical')",
            name=op.f("ck_test_cases_priority"),
        ),
        sa.CheckConstraint("kind IN ('manual', 'automated')", name=op.f("ck_test_cases_kind")),
        sa.CheckConstraint("status IN ('draft', 'active')", name=op.f("ck_test_cases_status")),
    )
    op.create_index(
        "ix_test_cases_project_id_is_archived_id",
        "test_cases",
        ["project_id", "is_archived", "id"],
    )
    op.create_table(
        "test_case_versions",
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("test_case_id", sa.BigInteger, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("preconditions", sa.Text, nullable=False),
        sa.Column("steps_json", postgresql.JSONB, nullable=False),
        sa.Column("created_by_ref", sa.Text, nullable=False),
        now_column("created_at"),
        sa.PrimaryKeyConstraint("test_case_id", "version", name="pk_test_case_versions"),
        sa.ForeignKeyConstraint(
            ["project_id", "test_case_id"],
            ["test_cases.project_id", "test_cases.id"],
            name="fk_test_case_versions_project_id_test_cases",
        ),
    )
    op.create_table(
        "deleted_test_case_keys",
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("key_code", sa.Text, nullable=False),
        sa.Column("last_revision", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("project_id", "key_code", name="pk_deleted_test_case_keys"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_deleted_test_case_keys_project_id_projects"
        ),
    )
    op.execute("""
        CREATE FUNCTION refuse_test_case_version_update() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'A stored version of a test case never changes';
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER test_case_versions_never_change
        BEFORE UPDATE ON test_case_versions
        FOR EACH ROW EXECUTE FUNCTION refuse_test_case_version_update()
    """)


def downgrade() -> None:
    op.drop_table("deleted_test_case_keys")
    op.drop_table("test_case_versions")
    op.execute("DROP FUNCTION refuse_test_case_version_update()")
    op.drop_table("test_cases")
    op.drop_column("projects", "last_case_number")
