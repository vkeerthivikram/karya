"""Add reporting history and outbox diagnostics without changing project policies."""

from alembic import op
import sqlalchemy as sa

revision = "af2401100011"
down_revision = "cc3d9927ad32"


def upgrade():
    op.add_column(
        "tasks",
        sa.Column("deadline_revision", sa.Integer, nullable=False, server_default="1"),
    )
    op.add_column("config", sa.Column("heartbeat", sa.Integer))
    for col in [
        sa.Column("revision", sa.Integer),
        sa.Column("stage", sa.String, nullable=False, server_default="Pending"),
        sa.Column("reason", sa.String),
        sa.Column("updated", sa.Integer),
        sa.Column("failures", sa.Integer, nullable=False, server_default="0"),
    ]:
        op.add_column("mail_jobs", col)
    op.execute("""UPDATE mail_jobs SET stage = CASE
        WHEN EXISTS (SELECT 1 FROM events e WHERE e.token = mail_jobs.token) THEN 'Sent'
        WHEN available IS NULL THEN 'Closed'
        WHEN lease IS NOT NULL THEN 'Sending'
        WHEN attempts > 0 THEN 'Retry scheduled' ELSE 'Pending' END""")
    op.create_index("ix_mail_jobs_task", "mail_jobs", ["task"])
    op.create_table(
        "completions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "task", sa.Integer, sa.ForeignKey("tasks.id"), nullable=False, index=True
        ),
        sa.Column("owner", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("actor", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("at", sa.Integer, nullable=False, index=True),
    )
    op.execute("""INSERT INTO completions(task,owner,actor,at)
        SELECT t.id,t.owner,e.actor,e.at FROM events e JOIN tasks t ON t.id=e.task
        WHERE e.action='status Done' AND t.owner IS NOT NULL AND e.at IS NOT NULL""")
    op.create_table(
        "mail_attempts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("token", sa.String, sa.ForeignKey("mail_jobs.token"), index=True),
        sa.Column("at", sa.Integer, nullable=False),
        sa.Column("stage", sa.String, nullable=False),
        sa.Column("reason", sa.String),
        sa.Column("actor", sa.Integer, sa.ForeignKey("users.id")),
    )

    # Cover bulk writes, account transfers and individual edits atomically.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""CREATE FUNCTION karya_cancel_jobs() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE stamp integer := floor(extract(epoch FROM clock_timestamp()));
        BEGIN
          WITH cancelled AS (
            UPDATE mail_jobs SET available=NULL, lease=NULL, title='', body='',
                updated=stamp, stage='Cancelled', reason=CASE
                WHEN NEW.archived<>'' THEN 'Archived'
                WHEN NEW.status='Done' THEN 'Completed'
                WHEN NEW.owner<>OLD.owner THEN 'Reassigned' ELSE 'Rescheduled' END
            WHERE task=NEW.id AND stage IN ('Pending','Retry scheduled','Failed','Sending')
              AND (lease IS NULL OR available<=stamp)
            RETURNING token,reason
          ) INSERT INTO mail_attempts(token,at,stage,reason)
            SELECT token,stamp,'Cancelled',reason FROM cancelled;
          RETURN NEW;
        END $$""")
        op.execute("""CREATE TRIGGER cancel_stale_mail AFTER UPDATE ON tasks FOR EACH ROW
            WHEN (NEW.owner IS DISTINCT FROM OLD.owner OR NEW.due IS DISTINCT FROM OLD.due
              OR (NEW.status='Done' AND OLD.status<>'Done')
              OR (NEW.archived<>'' AND OLD.archived=''))
            EXECUTE FUNCTION karya_cancel_jobs()""")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER cancel_stale_mail ON tasks")
        op.execute("DROP FUNCTION karya_cancel_jobs()")
    op.drop_table("mail_attempts")
    op.drop_table("completions")
    op.drop_index("ix_mail_jobs_task", table_name="mail_jobs")
    for key in ("revision", "stage", "reason", "updated", "failures"):
        op.drop_column("mail_jobs", key)
    op.drop_column("config", "heartbeat")
    op.drop_column("tasks", "deadline_revision")
