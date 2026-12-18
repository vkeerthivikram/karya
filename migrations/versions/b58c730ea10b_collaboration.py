"""Task lifecycle, preferences, discussion and local recovery."""

from alembic import op
import sqlalchemy as sa

revision = "b58c730ea10b"
down_revision = "97f865b42ab1"


def upgrade():
    for table, col in [
        ("users", "prefs"),
        ("projects", "details"),
        ("tasks", "details"),
    ]:
        op.add_column(
            table, sa.Column(col, sa.JSON(), nullable=False, server_default="{}")
        )
    op.add_column(
        "tasks", sa.Column("archived", sa.String(), nullable=False, server_default="")
    )
    op.add_column(
        "tasks", sa.Column("rank", sa.Integer(), nullable=False, server_default="0")
    )
    op.create_index("ix_tasks_project_archive", "tasks", ["project", "archived", "id"])
    op.create_index("ix_events_project_id", "events", ["project", "id"])
    op.create_table(
        "recovery",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            index=True,
            nullable=False,
        ),
    )
    op.create_table(
        "notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "task", sa.Integer(), sa.ForeignKey("tasks.id"), index=True, nullable=False
        ),
        sa.Column("author", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("at", sa.Integer()),
        sa.Column("reply", sa.Integer(), sa.ForeignKey("notes.id")),
        sa.Column("body", sa.String()),
        sa.Column("filename", sa.String()),
        sa.Column("payload", sa.LargeBinary()),
    )


def downgrade():
    op.drop_table("notes")
    op.drop_table("recovery")
    op.drop_index("ix_tasks_project_archive", table_name="tasks")
    op.drop_index("ix_events_project_id", table_name="events")
    for table, col in [
        ("tasks", "archived"),
        ("tasks", "rank"),
        ("tasks", "details"),
        ("projects", "details"),
        ("users", "prefs"),
    ]:
        op.drop_column(table, col)
