"""add username to user

Revision ID: c4f1a9b7d2e3
Revises: 9ef23b8a4d70
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "c4f1a9b7d2e3"
down_revision = "9ef23b8a4d70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user", sa.Column("username", sa.String(length=64), nullable=True)
    )
    op.create_index(
        op.f("ix_user_username"), "user", ["username"], unique=True
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_user_username"), table_name="user")
    op.drop_column("user", "username")
