""" add participant-level interest profiles """

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('interest_profiles',
    sa.Column('participant_id', sa.Uuid(), nullable=False),
    sa.Column('taxonomy_version', sa.String(length=16), nullable=False),
    sa.Column('profile', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('primary_interest_id', sa.String(length=16), nullable=True),
    sa.Column('requires_review', sa.Boolean(), nullable=False),
    sa.Column('llm_failed', sa.Boolean(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['participant_id'], ['participants.participant_id'], name=op.f('fk_interest_profiles_participant_id')),
    sa.PrimaryKeyConstraint('participant_id', name=op.f('pk_interest_profiles'))
    )


def downgrade() -> None:
    op.drop_table('interest_profiles')
