"""Sign in and projects

Revision ID: s01
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "s01"
down_revision = None
branch_labels = None
depends_on = None


def id_column() -> sa.Column[int]:
    return sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False)


def created_at() -> sa.Column[object]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "users",
        id_column(),
        sa.Column("email", sa.Text, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("is_superadmin", sa.Boolean, nullable=False),
        created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
    )
    op.create_table(
        "projects",
        id_column(),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("slug", sa.Text, nullable=False),
        created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
        sa.UniqueConstraint("slug", name="uq_projects_slug"),
    )
    op.create_table(
        "project_members",
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("role", sa.Text, nullable=False),
        created_at(),
        sa.PrimaryKeyConstraint("project_id", "user_id", name="pk_project_members"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_project_members_project_id_projects"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_project_members_user_id_users"),
        sa.CheckConstraint(
            "role IN ('viewer', 'qa_engineer', 'qa_lead', 'admin')",
            name=op.f("ck_project_members_role"),
        ),
    )
    op.create_index("ix_project_members_user_id", "project_members", ["user_id"])
    op.create_table(
        "project_api_tokens",
        id_column(),
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("token_hash", sa.Text, nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger, nullable=False),
        created_at(),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_project_api_tokens"),
        sa.UniqueConstraint("project_id", "name", name="uq_project_api_tokens_project_id_name"),
        sa.UniqueConstraint("token_hash", name="uq_project_api_tokens_token_hash"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_project_api_tokens_project_id_projects"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_project_api_tokens_created_by_user_id_users",
        ),
        sa.CheckConstraint("kind IN ('ci', 'agent')", name=op.f("ck_project_api_tokens_kind")),
        sa.CheckConstraint(
            "role IN ('viewer', 'qa_engineer', 'qa_lead')",
            name=op.f("ck_project_api_tokens_role"),
        ),
    )
    op.create_table(
        "audit_logs",
        id_column(),
        sa.Column("project_id", sa.BigInteger),
        sa.Column("actor_ref", sa.Text, nullable=False),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("entity_type", sa.Text, nullable=False),
        sa.Column("entity_id", sa.Text, nullable=False),
        sa.Column("changes_json", postgresql.JSONB, nullable=False),
        created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_audit_logs_project_id_projects"
        ),
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("project_api_tokens")
    op.drop_table("project_members")
    op.drop_table("projects")
    op.drop_table("users")
