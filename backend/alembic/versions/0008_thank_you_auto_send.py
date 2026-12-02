""" add thank-you scheduled auto send settings """

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('thank_you_auto_send',
    sa.Column('event_id', sa.Text(), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('updated_by', sa.String(length=64), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.ForeignKeyConstraint(['event_id'], ['events.event_id'], name=op.f('fk_thank_you_auto_send_event_id')),
    sa.PrimaryKeyConstraint('event_id', name=op.f('pk_thank_you_auto_send'))
    )


def downgrade() -> None:
    op.drop_table('thank_you_auto_send')
