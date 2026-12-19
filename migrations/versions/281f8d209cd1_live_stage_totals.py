"""Maintain exact live project counts in the task transaction."""

from alembic import op

revision = "281f8d209cd1"
down_revision = "fab4d8a4572c"


def upgrade():
    op.execute("""
        CREATE TABLE task_stage_totals (
            project integer REFERENCES projects(id) ON DELETE CASCADE,
            status varchar,
            total bigint NOT NULL,
            PRIMARY KEY (project, status)
        )
    """)
    # A statement can move many tasks or change none of the counted fields.
    # Combine deltas first, then lock only affected stages in a stable order.
    # No data from the task body or assignee is copied to the summary.
    for operation in ("insert", "update", "delete"):
        refs, changes = [], []
        if operation != "insert":
            refs.append("OLD TABLE AS old_tasks")
            changes.append(
                "SELECT project, status, -1 AS delta FROM old_tasks WHERE archived = ''"
            )
        if operation != "delete":
            refs.append("NEW TABLE AS new_tasks")
            changes.append(
                "SELECT project, status, 1 AS delta FROM new_tasks WHERE archived = ''"
            )
        op.execute(f"""
            CREATE FUNCTION count_task_{operation}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                INSERT INTO task_stage_totals AS stored (project, status, total)
                SELECT project, status, sum(delta)
                FROM ({" UNION ALL ".join(changes)}) AS changes
                WHERE project IS NOT NULL AND status IS NOT NULL
                GROUP BY project, status HAVING sum(delta) <> 0
                ORDER BY project, status
                ON CONFLICT (project, status) DO UPDATE SET total = stored.total + excluded.total;
                RETURN NULL;
            END;
            $$
        """)
        op.execute(f"""
            CREATE TRIGGER count_task_{operation} AFTER {operation} ON tasks
            REFERENCING {" ".join(refs)}
            FOR EACH STATEMENT EXECUTE FUNCTION count_task_{operation}()
        """)
    op.execute("""
        CREATE FUNCTION count_task_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM task_stage_totals;
            RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER count_task_truncate AFTER TRUNCATE ON tasks
        FOR EACH STATEMENT EXECUTE FUNCTION count_task_truncate()
    """)
    # CREATE TRIGGER holds a lock against concurrent writes through commit.
    op.execute("""
        INSERT INTO task_stage_totals
        SELECT project, status, count(*) FROM tasks
        WHERE archived = '' AND project IS NOT NULL AND status IS NOT NULL
        GROUP BY project, status
    """)


def downgrade():
    for operation in ("truncate", "delete", "update", "insert"):
        op.execute(f"DROP TRIGGER count_task_{operation} ON tasks")
        op.execute(f"DROP FUNCTION count_task_{operation}()")
    op.drop_table("task_stage_totals")
