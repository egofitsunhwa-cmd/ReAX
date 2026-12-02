""" C: sales status change history and inquiry records (FR-141, FR-145~147)

develop 의 0008(감사 메일 자동 발송)·0009(초안 기한) 다음에 잇는다.
"""

from alembic import op
import sqlalchemy as sa

revision = '0016'
down_revision = '0015'   # 통합 시 순서 정리 (사용자 계정 → 역할 변경 → 연락 기준 → 답변 담당 → 승인 → 영업)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('sales_status_changes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('handoff_id', sa.Integer(), nullable=False),
    sa.Column('from_status', sa.String(length=16), nullable=False),
    sa.Column('to_status', sa.String(length=16), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('follow_up_date', sa.Date(), nullable=True),
    sa.Column('changed_by', sa.String(length=64), nullable=False),
    sa.Column('changed_role', sa.String(length=8), nullable=False),
    sa.Column('changed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['handoff_id'], ['sales_handoffs.id'], name=op.f('fk_sales_status_changes_handoff_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_status_changes'))
    )
    op.create_index('ix_sales_status_changes_handoff_id', 'sales_status_changes', ['handoff_id'], unique=False)
    op.create_table('sales_inquiries',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('participant_id', sa.Uuid(as_uuid=False), nullable=False),
    sa.Column('handoff_id', sa.Integer(), nullable=False),
    sa.Column('inquiry_type', sa.String(length=16), nullable=False),
    sa.Column('inquiry_date', sa.Date(), nullable=False),
    sa.Column('recorded_by', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['handoff_id'], ['sales_handoffs.id'], name=op.f('fk_sales_inquiries_handoff_id')),
    sa.ForeignKeyConstraint(['participant_id'], ['participants.participant_id'], name=op.f('fk_sales_inquiries_participant_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_inquiries')),
    sa.UniqueConstraint('participant_id', name=op.f('uq_sales_inquiries_participant_id'))
    )


def downgrade() -> None:
    op.drop_table('sales_inquiries')
    op.drop_index('ix_sales_status_changes_handoff_id', table_name='sales_status_changes')
    op.drop_table('sales_status_changes')
