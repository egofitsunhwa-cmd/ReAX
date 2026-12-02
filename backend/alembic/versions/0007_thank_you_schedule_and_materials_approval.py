""" add thank-you send schedule columns and instructor materials approval """

from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('drafts', sa.Column('scheduled_send_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('drafts', sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('drafts', sa.Column('approved_by', sa.String(length=64), nullable=True))
    op.add_column('drafts', sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True))
    op.create_table('event_materials_approvals',
    sa.Column('event_id', sa.Text(), nullable=False),
    sa.Column('approved', sa.Boolean(), nullable=False),
    sa.Column('approved_by', sa.String(length=64), nullable=True),
    sa.Column('note', sa.String(length=300), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['event_id'], ['events.event_id'], name=op.f('fk_event_materials_approvals_event_id')),
    sa.PrimaryKeyConstraint('event_id', name=op.f('pk_event_materials_approvals'))
    )


def downgrade() -> None:
    op.drop_table('event_materials_approvals')
    op.drop_column('drafts', 'approved_at')
    op.drop_column('drafts', 'approved_by')
    op.drop_column('drafts', 'sent_at')
    op.drop_column('drafts', 'scheduled_send_at')
