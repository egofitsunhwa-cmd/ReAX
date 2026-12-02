""" add approval requests, delegations and logs (C: FR-109~120) """

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0014'
down_revision = '0013'   # 통합 시 순서 정리 (사용자 계정 → 역할 변경 → 연락 기준 → 답변 담당 → 승인 → 영업)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('approval_requests',
    sa.Column('draft_id', sa.Integer(), nullable=False),
    sa.Column('stage', sa.String(length=16), nullable=False),
    sa.Column('draft_version', sa.Integer(), nullable=False),
    sa.Column('individual', sa.Boolean(), nullable=False),
    sa.Column('individual_reasons', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('requested_by', sa.String(length=64), nullable=False),
    sa.Column('requested_role', sa.String(length=16), nullable=False),
    sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('decided_by', sa.String(length=64), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['draft_id'], ['drafts.id'], name=op.f('fk_approval_requests_draft_id_drafts')),
    sa.PrimaryKeyConstraint('draft_id', name=op.f('pk_approval_requests'))
    )
    op.create_index('ix_approval_requests_stage', 'approval_requests', ['stage'], unique=False)
    op.create_table('approval_delegations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('delegate', sa.String(length=64), nullable=True),
    sa.Column('kinds', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('include_individual', sa.Boolean(), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('canceled_by', sa.String(length=64), nullable=True),
    sa.Column('canceled_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_approval_delegations'))
    )
    op.create_table('approval_logs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('draft_id', sa.Integer(), nullable=False),
    sa.Column('action', sa.String(length=16), nullable=False),
    sa.Column('from_stage', sa.String(length=16), nullable=True),
    sa.Column('to_stage', sa.String(length=16), nullable=False),
    sa.Column('actor', sa.String(length=64), nullable=False),
    sa.Column('actor_role', sa.String(length=16), nullable=False),
    sa.Column('draft_version', sa.Integer(), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['draft_id'], ['drafts.id'], name=op.f('fk_approval_logs_draft_id_drafts')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_approval_logs'))
    )
    op.create_index('ix_approval_logs_draft_id', 'approval_logs', ['draft_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_approval_logs_draft_id', table_name='approval_logs')
    op.drop_table('approval_logs')
    op.drop_table('approval_delegations')
    op.drop_index('ix_approval_requests_stage', table_name='approval_requests')
    op.drop_table('approval_requests')
