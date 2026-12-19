"""Add workflow audit fields and foreign keys for suggestions, queries, and final codes

Revision ID: a8d3f2c19e4b
Revises: 7624eb73eb7f
Create Date: 2026-12-17 12:45:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "a8d3f2c19e4b"
down_revision = "7624eb73eb7f"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("suggestion", schema=None) as batch_op:
        batch_op.add_column(sa.Column("coder_id", sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column("decided_at", sa.DateTime(), nullable=True))

    with op.batch_alter_table("query", schema=None) as batch_op:
        batch_op.add_column(sa.Column("sugg_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("clinician_id", sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column("responded_at", sa.DateTime(), nullable=True))
        batch_op.create_foreign_key(
            "fk_query_suggestion",
            "suggestion",
            ["sugg_id"],
            ["sugg_id"],
        )

    with op.batch_alter_table("final_code", schema=None) as batch_op:
        batch_op.add_column(sa.Column("code_set_id", sa.String(length=50), nullable=True))
        batch_op.add_column(
            sa.Column(
                "is_principal",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.create_foreign_key(
            "fk_final_code_code",
            "code",
            ["code_set_id", "code"],
            ["code_set_id", "code"],
        )


def downgrade():
    with op.batch_alter_table("final_code", schema=None) as batch_op:
        batch_op.drop_constraint("fk_final_code_code", type_="foreignkey")
        batch_op.drop_column("is_principal")
        batch_op.drop_column("code_set_id")

    with op.batch_alter_table("query", schema=None) as batch_op:
        batch_op.drop_constraint("fk_query_suggestion", type_="foreignkey")
        batch_op.drop_column("responded_at")
        batch_op.drop_column("clinician_id")
        batch_op.drop_column("sugg_id")

    with op.batch_alter_table("suggestion", schema=None) as batch_op:
        batch_op.drop_column("decided_at")
        batch_op.drop_column("coder_id")
