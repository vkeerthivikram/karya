"""Store task details as JSONB and index live links and timeline dates."""

from alembic import op

revision = "fab4d8a4572c"
down_revision = "e93b521df081"


def upgrade():
    # Extracting dates and prerequisites from JSON text otherwise reparses
    # the full labels and custom fields on every projection and index update.
    op.execute("ALTER TABLE tasks ALTER COLUMN details TYPE jsonb USING details::jsonb")
    op.execute("""
        CREATE INDEX ix_tasks_active_children ON tasks (project, parent)
        INCLUDE (id, status) WHERE archived = '' AND parent IS NOT NULL
    """)
    op.execute("""
        CREATE INDEX ix_tasks_active_blockers
        ON tasks (project, ((details ->> 'blocked')::integer))
        INCLUDE (id, status)
        WHERE archived = '' AND (details ->> 'blocked')::integer <> 0
    """)
    op.execute("""
        CREATE INDEX ix_tasks_active_deadlines ON tasks (project, due, rank, id)
        WHERE archived = ''
    """)
    op.execute("""
        CREATE INDEX ix_tasks_archived_order ON tasks (project, rank, id)
        INCLUDE (status) WHERE archived <> ''
    """)
    op.execute("""
        CREATE INDEX ix_tasks_active_starts
        ON tasks (project, ((details ->> 'start')::integer))
        WHERE archived = '' AND (details ->> 'start')::integer > 0
    """)
    # The partial index has no data on how many rows have no blocker.
    # Without expression statistics the planner can estimate 99.5% linked.
    op.execute("""
        CREATE STATISTICS st_tasks_blocked ON ((details ->> 'blocked')::integer)
        FROM tasks
    """)
    op.execute("ANALYZE tasks")


def downgrade():
    op.execute("DROP STATISTICS st_tasks_blocked")
    op.drop_index("ix_tasks_active_starts", table_name="tasks")
    op.drop_index("ix_tasks_archived_order", table_name="tasks")
    op.drop_index("ix_tasks_active_deadlines", table_name="tasks")
    op.drop_index("ix_tasks_active_blockers", table_name="tasks")
    op.drop_index("ix_tasks_active_children", table_name="tasks")
    op.execute("ALTER TABLE tasks ALTER COLUMN details TYPE json USING details::json")
