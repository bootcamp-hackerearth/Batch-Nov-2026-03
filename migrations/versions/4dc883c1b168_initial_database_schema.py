"""Initial database schema"""

from alembic import op
import sqlalchemy as sa

revision = '4dc883c1b168'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'code_set',
        sa.Column('code_set_id', sa.String(64), nullable=False),
        sa.Column('system', sa.String(20), nullable=False),
        sa.Column('version', sa.String(50), nullable=False),
        sa.Column('effective_from', sa.Date(), nullable=False),
        sa.Column('effective_to', sa.Date(), nullable=True),
        sa.PrimaryKeyConstraint('code_set_id')
    )

    op.create_table(
        'encounter',
        sa.Column('enc_id', sa.String(36), nullable=False),
        sa.Column('patient_ref', sa.String(100), nullable=False),
        sa.Column('setting', sa.String(20), nullable=False),
        sa.Column('admit_date', sa.Date(), nullable=True),
        sa.Column('discharge_date', sa.Date(), nullable=True),
        sa.Column('dos', sa.Date(), nullable=True),
        sa.Column('payer', sa.String(100), nullable=True),
        sa.Column('status', sa.String(20), nullable=False),
        sa.PrimaryKeyConstraint('enc_id')
    )

    op.create_table(
        'code',
        sa.Column('code_set_id', sa.String(64), nullable=False),
        sa.Column('code', sa.String(32), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('billable', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ['code_set_id'], ['code_set.code_set_id']
        ),
        sa.PrimaryKeyConstraint('code_set_id', 'code')
    )

    op.create_table(
        'drg_result',
        sa.Column('enc_id', sa.String(36), nullable=False),
        sa.Column('drg_code', sa.String(10), nullable=False),
        sa.Column('drg_version', sa.String(50), nullable=False),
        sa.Column('grouped_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['enc_id'], ['encounter.enc_id']
        ),
        sa.PrimaryKeyConstraint('enc_id')
    )

    op.create_table(
        'final_code',
        sa.Column('enc_id', sa.String(36), nullable=False),
        sa.Column('seq', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(32), nullable=False),
        sa.Column('type', sa.String(10), nullable=False),
        sa.Column('poa', sa.String(1), nullable=True),
        sa.ForeignKeyConstraint(
            ['enc_id'], ['encounter.enc_id']
        ),
        sa.PrimaryKeyConstraint('enc_id', 'seq')
    )

    op.create_table(
        'note',
        sa.Column('note_id', sa.String(36), nullable=False),
        sa.Column('enc_id', sa.String(36), nullable=False),
        sa.Column('author_role', sa.String(20), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('signed_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['enc_id'], ['encounter.enc_id']
        ),
        sa.PrimaryKeyConstraint('note_id')
    )

    op.create_table(
        'query',
        sa.Column('query_id', sa.String(36), nullable=False),
        sa.Column('enc_id', sa.String(36), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('options', sa.JSON(), nullable=False),
        sa.Column('response', sa.Text(), nullable=True),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('due_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['enc_id'], ['encounter.enc_id']
        ),
        sa.PrimaryKeyConstraint('query_id')
    )

    op.create_table(
        'suggestion',
        sa.Column('sugg_id', sa.String(36), nullable=False),
        sa.Column('enc_id', sa.String(36), nullable=False),
        sa.Column('code', sa.String(32), nullable=False),
        sa.Column('code_set_id', sa.String(64), nullable=False),
        sa.Column('type', sa.String(10), nullable=False),
        sa.Column(
            'confidence',
            sa.Numeric(precision=4, scale=3),
            nullable=False
        ),
        sa.Column('evidence_note_id', sa.String(36), nullable=False),
        sa.Column('evidence_sentence_no', sa.Integer(), nullable=False),
        sa.Column('evidence_text', sa.Text(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.PrimaryKeyConstraint('sugg_id')
    )

    op.create_index(
        'enc_id', 'suggestion', ['enc_id']
    )

    op.create_index(
        'code_set_id', 'suggestion', ['code_set_id']
    )

    op.create_index(
        'evidence_note_id', 'suggestion', ['evidence_note_id']
    )

    op.create_foreign_key(
        'suggestion_ibfk_1',
        'suggestion',
        'encounter',
        ['enc_id'],
        ['enc_id']
    )

    op.create_foreign_key(
        'suggestion_ibfk_2',
        'suggestion',
        'code_set',
        ['code_set_id'],
        ['code_set_id']
    )

    op.create_foreign_key(
        'suggestion_ibfk_3',
        'suggestion',
        'note',
        ['evidence_note_id'],
        ['note_id']
    )


def downgrade():
    op.drop_table('suggestion')
    op.drop_table('query')
    op.drop_table('note')
    op.drop_table('final_code')
    op.drop_table('drg_result')
    op.drop_table('code')
    op.drop_table('encounter')
    op.drop_table('code_set')