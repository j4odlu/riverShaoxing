"""M7 shared authentication windows and credential token revocation.
Revision ID: 9ef23b8a4d70
Revises: 7a2989c3fa3a
"""

import sqlalchemy as sa
from alembic import op

revision = "9ef23b8a4d70"
down_revision = "7a2989c3fa3a"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "user",
        sa.Column("auth_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_table(
        "auththrottle",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auththrottle_expires_at", "auththrottle", ["expires_at"])


def downgrade():
    op.drop_index("ix_auththrottle_expires_at", table_name="auththrottle")
    op.drop_table("auththrottle")
    op.drop_column("user", "auth_version")
