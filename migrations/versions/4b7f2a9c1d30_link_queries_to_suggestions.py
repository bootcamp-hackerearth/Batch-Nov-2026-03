"""link auto-generated queries to suggestions

Revision ID: 4b7f2a9c1d30
Revises: 23f4c9d71a62
Create Date: 2026-12-16

"""

from alembic import op
import sqlalchemy as sa

revision = "4b7f2a9c1d30"
down_revision = "23f4c9d71a62"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("query") as batch_op:
        batch_op.add_column(sa.Column("sugg_id", sa.String(length=36), nullable=True))
        batch_op.create_unique_constraint("uq_query_sugg_id", ["sugg_id"])
        batch_op.create_foreign_key(
            "fk_query_sugg_id_suggestion",
            "suggestion",
            ["sugg_id"],
            ["sugg_id"],
            ondelete="SET NULL",
        )


def downgrade():
    with op.batch_alter_table("query") as batch_op:
        batch_op.drop_constraint("fk_query_sugg_id_suggestion", type_="foreignkey")
        batch_op.drop_constraint("uq_query_sugg_id", type_="unique")
        batch_op.drop_column("sugg_id")
