"""Keep the actual escalation time. Historical rows have unknown timing."""
from alembic import op
import sqlalchemy as sa

revision = "7e31b26490da"
down_revision = "c746479c133c"
branch_labels = depends_on = None


def upgrade():
    op.add_column("query", sa.Column("escalated_at", sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column("query", "escalated_at")
