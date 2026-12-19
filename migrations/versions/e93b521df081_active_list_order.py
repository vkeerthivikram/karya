"""Page through active tasks in project order."""

import sqlalchemy as sa
from alembic import op

revision = "e93b521df081"
down_revision = "d8b441cf0201"


def upgrade():
    # The board index groups by status before rank. List interleaves stages.
    op.create_index(
        "ix_tasks_active_list_order",
        "tasks",
        ["project", "rank", "id"],
        postgresql_where=sa.text("archived = ''"),
    )


def downgrade():
    op.drop_index("ix_tasks_active_list_order", table_name="tasks")
