""" answer assignments (FR-199): who writes the answer for an answer mail """

from alembic import op
import sqlalchemy as sa

revision = '0013'
down_revision = '0012'   # 통합 시 순서 정리 (사용자 계정 → 역할 변경 → 연락 기준 → 답변 담당 → 승인 → 영업)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('answer_assignments',
    sa.Column('draft_id', sa.Integer(), nullable=False),
    sa.Column('assignee_role', sa.String(length=16), nullable=False),
    sa.Column('assignee_name', sa.String(length=64), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('assigned_by', sa.String(length=64), nullable=False),
    sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['draft_id'], ['drafts.id'], name=op.f('fk_answer_assignments_draft_id_drafts')),
    sa.PrimaryKeyConstraint('draft_id', name=op.f('pk_answer_assignments'))
    )


def downgrade() -> None:
    op.drop_table('answer_assignments')
