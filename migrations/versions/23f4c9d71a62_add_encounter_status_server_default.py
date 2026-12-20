"""add encounter status server default

Revision ID: 23f4c9d71a62
Revises: d9702d31ae11
Create Date: 2026-12-16

"""

from alembic import op
import sqlalchemy as sa

revision = "23f4c9d71a62"
down_revision = "d9702d31ae11"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "encounter", "status", existing_type=sa.String(16), server_default="open"
    )


def downgrade():
    op.alter_column(
        "encounter", "status", existing_type=sa.String(16), server_default=None
    )
