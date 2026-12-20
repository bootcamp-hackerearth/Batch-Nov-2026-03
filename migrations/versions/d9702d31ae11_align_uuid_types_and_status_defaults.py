"""align uuid types and status defaults

Revision ID: d9702d31ae11
Revises: fb4ea13f34e2
Create Date: 2026-12-16 03:58:03.660920

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision = "d9702d31ae11"
down_revision = "fb4ea13f34e2"
branch_labels = None
depends_on = None


def upgrade():
    # MySQL requires FK checks off while the matching CHAR(36) columns change.
    op.execute("SET FOREIGN_KEY_CHECKS=0")
    with op.batch_alter_table("drg_result", schema=None) as batch_op:
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("encounter", schema=None) as batch_op:
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("final_code", schema=None) as batch_op:
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("note", schema=None) as batch_op:
        batch_op.alter_column(
            "note_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("query", schema=None) as batch_op:
        batch_op.alter_column(
            "query_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("suggestion", schema=None) as batch_op:
        batch_op.alter_column(
            "sugg_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "evidence_note_id",
            existing_type=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            type_=mysql.CHAR(length=36),
            existing_nullable=False,
        )

    op.alter_column(
        "suggestion", "status", existing_type=sa.String(16), server_default="pending"
    )
    op.alter_column(
        "query", "status", existing_type=sa.String(16), server_default="open"
    )
    op.execute("SET FOREIGN_KEY_CHECKS=1")


def downgrade():
    op.execute("SET FOREIGN_KEY_CHECKS=0")
    op.alter_column("query", "status", existing_type=sa.String(16), server_default=None)
    op.alter_column(
        "suggestion", "status", existing_type=sa.String(16), server_default=None
    )
    with op.batch_alter_table("suggestion", schema=None) as batch_op:
        batch_op.alter_column(
            "evidence_note_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "sugg_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("query", schema=None) as batch_op:
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "query_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("note", schema=None) as batch_op:
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "note_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("final_code", schema=None) as batch_op:
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("encounter", schema=None) as batch_op:
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )

    with op.batch_alter_table("drg_result", schema=None) as batch_op:
        batch_op.alter_column(
            "enc_id",
            existing_type=mysql.CHAR(length=36),
            type_=mysql.VARCHAR(collation="utf8mb4_unicode_ci", length=36),
            existing_nullable=False,
        )

    op.execute("SET FOREIGN_KEY_CHECKS=1")
