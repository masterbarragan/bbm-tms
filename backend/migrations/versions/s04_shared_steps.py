"""Shared steps

Revision ID: s04
Revises: s03
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "s04"
down_revision = "s03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    now = sa.func.now()
    op.create_table(
        "shared_steps",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("steps_json", postgresql.JSONB, nullable=False),
        sa.Column("is_archived", sa.Boolean, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("created_by_ref", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_by_ref", sa.Text, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_shared_steps"),
        sa.UniqueConstraint("project_id", "name", name="uq_shared_steps_project_id_name"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_shared_steps_project_id_projects"
        ),
    )
    op.create_index(
        "ix_test_case_versions_steps_json",
        "test_case_versions",
        ["steps_json"],
        postgresql_using="gin",
        postgresql_ops={"steps_json": "jsonb_path_ops"},
        postgresql_with={"fastupdate": "off"},
    )


def downgrade() -> None:
    """The text of shared steps stays in the cases, as ordinary steps that S03 can read."""
    op.drop_index("ix_test_case_versions_steps_json", "test_case_versions")
    # The only time that stored versions are rewritten. What they say stays the same.
    trigger = "TRIGGER test_case_versions_never_change"
    op.execute(f"ALTER TABLE test_case_versions DISABLE {trigger}")
    op.execute("""
        UPDATE test_case_versions v SET steps_json = (
            SELECT coalesce(jsonb_agg(step.value ORDER BY entry.place, step.place), '[]')
            FROM jsonb_array_elements(v.steps_json) WITH ORDINALITY entry (value, place)
            CROSS JOIN LATERAL jsonb_array_elements(
                CASE WHEN entry.value ? 'shared_step_id' THEN entry.value -> 'steps'
                ELSE jsonb_build_array(entry.value) END
            ) WITH ORDINALITY step (value, place)
        )
        WHERE jsonb_path_exists(v.steps_json, '$[*].shared_step_id')
    """)
    op.execute(f"ALTER TABLE test_case_versions ENABLE {trigger}")
    op.drop_table("shared_steps")
