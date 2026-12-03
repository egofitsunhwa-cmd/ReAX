from alembic import op
import sqlalchemy as sa

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("survey_responses", sa.Column("contact_confirmed_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("survey_responses", "contact_confirmed_at")
