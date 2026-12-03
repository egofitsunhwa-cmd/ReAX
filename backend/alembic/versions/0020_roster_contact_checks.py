from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "roster_contact_checks",
        sa.Column("check_id", sa.Uuid, primary_key=True),
        sa.Column("event_id", sa.Text(), sa.ForeignKey("events.event_id"), nullable=False),
        sa.Column("source_key", sa.Text, nullable=False),
        sa.Column("profile", JSONB, nullable=False),
        sa.Column("participation", JSONB, nullable=False),
        sa.Column("consent", JSONB, nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("event_id", "source_key"),
    )


def downgrade() -> None:
    op.drop_table("roster_contact_checks")
