""" add approval delay alert mails and alerts (C: FR-125) """

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0015'
down_revision = '0014'   # 통합 시 순서 정리 (사용자 계정 → 역할 변경 → 연락 기준 → 답변 담당 → 승인 → 영업)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('approval_alert_mails',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('alert_date', sa.Date(), nullable=False),
    sa.Column('recipients', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('subject', sa.Text(), nullable=False),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_approval_alert_mails'))
    )
    op.create_table('approval_alerts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('draft_id', sa.Integer(), nullable=False),
    sa.Column('stage', sa.String(length=16), nullable=False),
    sa.Column('mail_id', sa.Integer(), nullable=False),
    sa.Column('deadline_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['draft_id'], ['drafts.id'], name=op.f('fk_approval_alerts_draft_id_drafts')),
    sa.ForeignKeyConstraint(['mail_id'], ['approval_alert_mails.id'], name=op.f('fk_approval_alerts_mail_id_approval_alert_mails')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_approval_alerts')),
    sa.UniqueConstraint('draft_id', 'stage', name='uq_approval_alerts_draft_id_stage')
    )


def downgrade() -> None:
    op.drop_table('approval_alerts')
    op.drop_table('approval_alert_mails')
