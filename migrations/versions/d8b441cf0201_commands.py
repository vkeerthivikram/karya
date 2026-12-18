"""Deduplicate commands and durably schedule reminder delivery."""

import sqlalchemy as sa
from alembic import op

revision = "d8b441cf0201"
down_revision = "c7e82853310a"


def upgrade():
    op.create_table(
        "command_receipts",
        sa.Column("actor", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON, nullable=False),
        sa.Column("at", sa.Integer, index=True),
    )
    op.create_table(
        "mail_jobs",
        sa.Column("token", sa.String(180), primary_key=True),
        sa.Column("task", sa.Integer, sa.ForeignKey("tasks.id"), nullable=False),
        sa.Column("recipient", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("owner", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("deadline", sa.Integer, nullable=False),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("body", sa.String, nullable=False),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("available", sa.Integer, index=True),
        sa.Column("lease", sa.String),
    )
    for table, cols in [
        ("tasks", ["project", "archived", "status", "rank", "id"]),
        ("tasks", ["parent", "archived"]),
        ("events", ["actor", "at"]),
        ("events", ["recipient", "id"]),
        ("members", ["user", "active", "project"]),
    ]:
        op.create_index("ix_" + table + "_" + "_".join(cols), table, cols)


def downgrade():
    for name, table in [
        ("tasks_project_archived_status_rank_id", "tasks"),
        ("tasks_parent_archived", "tasks"),
        ("events_actor_at", "events"),
        ("events_recipient_id", "events"),
        ("members_user_active_project", "members"),
    ]:
        op.drop_index("ix_" + name, table_name=table)
    op.drop_table("mail_jobs")
    op.drop_table("command_receipts")
