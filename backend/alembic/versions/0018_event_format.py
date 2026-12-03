from alembic import op
import sqlalchemy as sa

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("events", sa.Column("event_format", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_events_event_format"), "events", "event_format IN ('오프라인', '온라인')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_events_event_format"), "events", type_="check")
    op.drop_column("events", "event_format")
