"""Case reviews

Revision ID: s05
Revises: s04
"""

import sqlalchemy as sa
from alembic import op

revision = "s05"
down_revision = "s04"
branch_labels = None
depends_on = None

STATUS = "ck_test_cases_review_status"
CURRENT = "ck_test_cases_approval_is_current"
APPROVER = "fk_test_cases_approved_by_user_id_users"
VERSION = "uq_test_case_versions_project_id_test_case_id_version"


def upgrade() -> None:
    op.add_column(
        "test_cases", sa.Column("review_status", sa.Text, server_default="none", nullable=False)
    )
    op.add_column("test_cases", sa.Column("reviewed_version", sa.Integer))
    op.add_column("test_cases", sa.Column("approved_by_user_id", sa.BigInteger))
    op.add_column("test_cases", sa.Column("approved_at", sa.DateTime(timezone=True)))
    op.add_column("test_cases", sa.Column("submitted_by_ref", sa.Text))
    op.add_column("test_cases", sa.Column("submitted_at", sa.DateTime(timezone=True)))
    op.create_foreign_key(APPROVER, "test_cases", "users", ["approved_by_user_id"], ["id"])
    op.create_check_constraint(
        op.f(STATUS),
        "test_cases",
        "review_status IN ('none', 'pending', 'changes_requested', 'approved')",
    )
    op.create_check_constraint(
        op.f(CURRENT),
        "test_cases",
        "review_status <> 'approved' OR reviewed_version IS NOT DISTINCT FROM current_version",
    )
    op.create_index(
        "ix_test_cases_review_queue",
        "test_cases",
        ["project_id", "submitted_at", "id"],
        postgresql_where=sa.text("review_status = 'pending'"),
    )
    op.create_unique_constraint(
        VERSION, "test_case_versions", ["project_id", "test_case_id", "version"]
    )
    op.create_table(
        "test_case_reviews",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
        sa.Column("project_id", sa.BigInteger, nullable=False),
        sa.Column("test_case_id", sa.BigInteger, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("comment", sa.Text, nullable=False),
        sa.Column("actor_ref", sa.Text, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_test_case_reviews"),
        sa.ForeignKeyConstraint(
            ["project_id", "test_case_id", "version"],
            [
                "test_case_versions.project_id",
                "test_case_versions.test_case_id",
                "test_case_versions.version",
            ],
            name="fk_test_case_reviews_project_id_test_case_versions",
        ),
        sa.CheckConstraint(
            "action IN ('submitted', 'commented', 'changes_requested', 'approved', 'withdrawn')",
            name=op.f("ck_test_case_reviews_action"),
        ),
    )
    op.create_index(
        "ix_test_case_reviews_case",
        "test_case_reviews",
        ["project_id", "test_case_id", "id"],
    )
    op.execute("""
        CREATE FUNCTION refuse_test_case_review_update() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'A review of a test case never changes and is never deleted';
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER test_case_reviews_never_change
        BEFORE UPDATE OR DELETE ON test_case_reviews
        FOR EACH ROW EXECUTE FUNCTION refuse_test_case_review_update()
    """)


def downgrade() -> None:
    op.drop_table("test_case_reviews")
    op.execute("DROP FUNCTION refuse_test_case_review_update()")
    op.drop_constraint(VERSION, "test_case_versions")
    op.drop_index("ix_test_cases_review_queue", "test_cases")
    op.drop_constraint(op.f(CURRENT), "test_cases")
    op.drop_constraint(op.f(STATUS), "test_cases")
    for name in (
        "submitted_at",
        "submitted_by_ref",
        "approved_at",
        "approved_by_user_id",
        "reviewed_version",
        "review_status",
    ):
        op.drop_column("test_cases", name)
