"""Add drg_reference and audit_sample tables and audit weight columns on drg_result

Revision ID: c4e9b1d72f3a
Revises: a8d3f2c19e4b
Create Date: 2026-12-17 18:10:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "c4e9b1d72f3a"
down_revision = "a8d3f2c19e4b"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "drg_reference",
        sa.Column("code_set_id", sa.String(length=50), nullable=False),
        sa.Column("drg_code", sa.String(length=20), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("mdc", sa.String(length=10), nullable=True),
        sa.Column("drg_type", sa.String(length=10), nullable=True),
        sa.Column("weight", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.ForeignKeyConstraint(
            ["code_set_id"],
            ["code_set.code_set_id"],
            name="fk_drg_reference_code_set",
        ),
        sa.PrimaryKeyConstraint("code_set_id", "drg_code"),
    )

    op.create_table(
        "audit_sample",
        sa.Column("sample_id", sa.String(length=36), nullable=False),
        sa.Column("enc_id", sa.String(length=36), nullable=False),
        sa.Column("audit_year", sa.Integer(), nullable=True),
        sa.Column("audit_month", sa.Integer(), nullable=True),
        sa.Column("sample_pct", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("initial_drg_code", sa.String(length=20), nullable=False),
        sa.Column("final_drg_code", sa.String(length=20), nullable=False),
        sa.Column("initial_weight", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("final_weight", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("selected_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["enc_id"],
            ["encounter.enc_id"],
            name="fk_audit_sample_encounter",
        ),
        sa.PrimaryKeyConstraint("sample_id"),
    )

    with op.batch_alter_table("drg_result", schema=None) as batch_op:
        batch_op.add_column(sa.Column("initial_drg_code", sa.String(length=20), nullable=True))
        batch_op.add_column(
            sa.Column("initial_weight", sa.Numeric(precision=10, scale=4), nullable=True)
        )
        batch_op.add_column(
            sa.Column("final_weight", sa.Numeric(precision=10, scale=4), nullable=True)
        )
        batch_op.add_column(sa.Column("eligible_for_audit", sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column("finalised_date", sa.Date(), nullable=True))


def downgrade():
    with op.batch_alter_table("drg_result", schema=None) as batch_op:
        batch_op.drop_column("finalised_date")
        batch_op.drop_column("eligible_for_audit")
        batch_op.drop_column("final_weight")
        batch_op.drop_column("initial_weight")
        batch_op.drop_column("initial_drg_code")

    op.drop_table("audit_sample")
    op.drop_table("drg_reference")
