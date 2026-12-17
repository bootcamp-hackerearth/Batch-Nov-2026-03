
"""Add finalising coder and independent audit review fields

Revision ID: dd9b08ac9425
Revises: c15a54548339
Create Date: 2026-12-17 15:15:04.049991

"""

from alembic import op
import sqlalchemy as sa


revision = "dd9b08ac9425"
down_revision = "c15a54548339"
branch_labels = None
depends_on = None


def upgrade():

    with op.batch_alter_table("audit_record", schema=None) as batch_op:

        batch_op.add_column(
            sa.Column("reviewer_id", sa.String(100), nullable=True)
        )

        batch_op.add_column(
            sa.Column("review_outcome", sa.String(20), nullable=True)
        )

        batch_op.add_column(
            sa.Column("review_notes", sa.Text(), nullable=True)
        )

        batch_op.add_column(
            sa.Column("reviewed_at", sa.DateTime(), nullable=True)
        )

        batch_op.create_check_constraint(
            "ck_audit_review_outcome",
            "review_outcome IS NULL OR "
            "review_outcome IN ('confirmed', 'discrepancy')"
        )

        batch_op.create_check_constraint(
            "ck_audit_review_consistency",
            "(reviewer_id IS NULL AND review_outcome IS NULL "
            "AND reviewed_at IS NULL AND review_notes IS NULL) "
            "OR (reviewer_id IS NOT NULL "
            "AND review_outcome IS NOT NULL "
            "AND reviewed_at IS NOT NULL "
            "AND selected_for_audit = 1)"
        )

    with op.batch_alter_table("encounter", schema=None) as batch_op:

        batch_op.add_column(
            sa.Column("finalised_by", sa.String(100), nullable=True)
        )


def downgrade():

    with op.batch_alter_table("encounter", schema=None) as batch_op:

        batch_op.drop_column("finalised_by")

    with op.batch_alter_table("audit_record", schema=None) as batch_op:

        batch_op.drop_constraint(
            "ck_audit_review_consistency",
            type_="check"
        )

        batch_op.drop_constraint(
            "ck_audit_review_outcome",
            type_="check"
        )

        batch_op.drop_column("reviewed_at")
        batch_op.drop_column("review_notes")
        batch_op.drop_column("review_outcome")
        batch_op.drop_column("reviewer_id")
