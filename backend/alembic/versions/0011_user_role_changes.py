""" user role change log (FR-167). 합칠 때 다른 브랜치의 0010·0011 과 순서를 맞춘다 """

from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('user_role_changes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('login_id', sa.String(length=64), nullable=False),
    sa.Column('old_role', sa.String(length=16), nullable=False),
    sa.Column('new_role', sa.String(length=16), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('changed_by', sa.String(length=64), nullable=False),
    sa.Column('changed_by_role', sa.String(length=16), nullable=False),
    sa.Column('changed_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_user_role_changes'))
    )
    op.create_index('ix_user_role_changes_login_id', 'user_role_changes', ['login_id'])


def downgrade() -> None:
    op.drop_index('ix_user_role_changes_login_id', table_name='user_role_changes')
    op.drop_table('user_role_changes')
