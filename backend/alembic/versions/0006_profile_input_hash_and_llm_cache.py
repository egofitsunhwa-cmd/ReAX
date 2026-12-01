""" add profile input_hash and llm analysis cache """

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('interest_profiles', sa.Column('input_hash', sa.String(length=40), nullable=True))
    op.create_table('llm_analysis_cache',
    sa.Column('key', sa.String(length=40), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('model', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('key', name=op.f('pk_llm_analysis_cache'))
    )


def downgrade() -> None:
    op.drop_table('llm_analysis_cache')
    op.drop_column('interest_profiles', 'input_hash')
