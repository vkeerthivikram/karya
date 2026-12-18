"""Track mail receipts and reject changes to recorded activity."""

from alembic import op
import sqlalchemy as sa

revision = "c7e82853310a"
down_revision = "b58c730ea10b"


def upgrade():
    op.add_column("events", sa.Column("provider_id", sa.String()))
    op.create_unique_constraint("events_provider_id_key", "events", ["provider_id"])
    op.execute(
        "CREATE FUNCTION preserve_karya_events() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Activity records are append only'; END; $$"
    )
    op.execute(
        "CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON events FOR EACH STATEMENT EXECUTE FUNCTION preserve_karya_events()"
    )


def downgrade():
    op.execute("DROP TRIGGER events_append_only ON events")
    op.execute("DROP FUNCTION preserve_karya_events()")
    op.drop_constraint("events_provider_id_key", "events", type_="unique")
    op.drop_column("events", "provider_id")
