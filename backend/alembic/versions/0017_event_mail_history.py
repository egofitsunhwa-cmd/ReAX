""" add past thank-you mail history per event (from the original event list) """

from alembic import op
import sqlalchemy as sa

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('event_mail_history',
    sa.Column('event_id', sa.Text(), nullable=False),
    sa.Column('thank_you_sent_on', sa.Date(), nullable=True),
    sa.Column('note', sa.String(length=300), nullable=True),
    sa.Column('source', sa.String(length=200), nullable=False),
    sa.Column('loaded_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['event_id'], ['events.event_id'], name=op.f('fk_event_mail_history_event_id_events')),
    sa.PrimaryKeyConstraint('event_id', name=op.f('pk_event_mail_history'))
    )


def downgrade() -> None:
    op.drop_table('event_mail_history')
