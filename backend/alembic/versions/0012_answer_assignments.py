""" answer assignments (FR-199): who writes the answer for an answer mail """

from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'   # 0011_contact_criteria. 다른 브랜치의 0010·0011 과 합칠 때 번호를 다시 맞춘다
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
