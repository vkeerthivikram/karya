"""Revocable opaque sessions shared by workstation and Firebase logins."""

from alembic import op
import sqlalchemy as sa

revision = "97f865b42ab1"
down_revision = "ad6e7aa41497"


def upgrade():
    op.create_table(
        "web_sessions",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("authenticated", sa.Integer(), nullable=False),
        sa.Column("expires", sa.Integer(), nullable=False),
        sa.Column("local", sa.Boolean(), nullable=False),
    )
    for field in ("user_id", "expires"):
        op.create_index("ix_web_sessions_" + field, "web_sessions", [field])


def downgrade():
    op.drop_table("web_sessions")
