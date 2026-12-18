"""add query escalation and advisor notification tracking

Revision ID: ef7e4dd5cacb
Revises: dd9b08ac9425
Create Date: 2026-12-17 15:35:55.735293

"""
from alembic import op
import sqlalchemy as sa


revision = "ef7e4dd5cacb"
down_revision = "dd9b08ac9425"
branch_labels = None
depends_on = None


def upgrade():

    with op.batch_alter_table("query", schema=None) as batch_op:

        batch_op.add_column(
            sa.Column(
                "escalated_at",
                sa.DateTime(),
                nullable=True
            )
        )

        batch_op.add_column(
            sa.Column(
                "advisor_notification_status",
                sa.String(length=20),
                nullable=True
            )
        )

        batch_op.add_column(
            sa.Column(
                "advisor_notified_at",
                sa.DateTime(),
                nullable=True
            )
        )

        batch_op.create_check_constraint(
            "ck_query_notification_status",
            "advisor_notification_status IS NULL OR "
            "advisor_notification_status IN ('pending', 'delivered')"
        )

        batch_op.create_check_constraint(
            "ck_query_escalation_time",
            "escalated_at IS NULL OR escalated_at >= due_at"
        )

        batch_op.create_check_constraint(
            "ck_query_notification_consistency",
            "(advisor_notification_status IS NULL "
            "AND advisor_notified_at IS NULL) OR "
            "(advisor_notification_status IS NOT NULL "
            "AND escalated_at IS NOT NULL AND "
            "((advisor_notification_status = 'pending' "
            "AND advisor_notified_at IS NULL) OR "
            "(advisor_notification_status = 'delivered' "
            "AND advisor_notified_at IS NOT NULL "
            "AND advisor_notified_at >= escalated_at)))"
        )


def downgrade():

    with op.batch_alter_table("query", schema=None) as batch_op:

        batch_op.drop_constraint(
            "ck_query_notification_consistency",
            type_="check"
        )

        batch_op.drop_constraint(
            "ck_query_escalation_time",
            type_="check"
        )

        batch_op.drop_constraint(
            "ck_query_notification_status",
            type_="check"
        )

        batch_op.drop_column("advisor_notified_at")
        batch_op.drop_column("advisor_notification_status")
        batch_op.drop_column("escalated_at")
