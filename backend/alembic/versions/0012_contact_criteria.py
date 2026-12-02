""" contact criteria (FR-105): current values, change history, manager change requests """

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0012'
down_revision = '0011'   # 통합 시 순서 정리 (사용자 계정 → 역할 변경 → 연락 기준 → 답변 담당 → 승인 → 영업)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('contact_criteria',
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('updated_by', sa.String(length=64), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('key', name=op.f('pk_contact_criteria'))
    )
    op.create_table('contact_criteria_history',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('old_value', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('new_value', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('action', sa.String(length=16), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('actor', sa.String(length=64), nullable=False),
    sa.Column('actor_role', sa.String(length=16), nullable=False),
    sa.Column('requested_by', sa.String(length=64), nullable=True),
    sa.Column('changed_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_contact_criteria_history'))
    )
    op.create_index('ix_contact_criteria_history_key', 'contact_criteria_history', ['key'], unique=False)
    op.create_table('contact_criteria_requests',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('proposed_value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('requested_by', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('decided_by', sa.String(length=64), nullable=True),
    sa.Column('decision_note', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_contact_criteria_requests'))
    )
    op.create_index('ix_contact_criteria_requests_status', 'contact_criteria_requests', ['status'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_contact_criteria_requests_status', table_name='contact_criteria_requests')
    op.drop_table('contact_criteria_requests')
    op.drop_index('ix_contact_criteria_history_key', table_name='contact_criteria_history')
    op.drop_table('contact_criteria_history')
    op.drop_table('contact_criteria')
