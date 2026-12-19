"""Seek the latest event for each visibility rule independently."""

from alembic import op
import sqlalchemy as sa

revision = "cc3d9927ad32"
down_revision = "281f8d209cd1"


def upgrade():
    op.create_index("ix_events_actor_id", "events", ["actor", "id"])
    op.create_index(
        "ix_events_requests",
        "events",
        ["id"],
        postgresql_where=sa.text("action = 'request'"),
    )
    op.create_index(
        "ix_events_approvals",
        "events",
        ["actor", "id"],
        postgresql_where=sa.text("action IN ('approve accept', 'approve reject')"),
    )


def downgrade():
    op.drop_index("ix_events_approvals", table_name="events")
    op.drop_index("ix_events_requests", table_name="events")
    op.drop_index("ix_events_actor_id", table_name="events")
