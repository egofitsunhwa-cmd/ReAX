"""Preserve previous emails after participant merges."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "participant_email_aliases",
        sa.Column("normalized_email", sa.Text(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["participants.participant_id"],
            name="fk_participant_email_aliases_participant_id",
        ),
        sa.PrimaryKeyConstraint(
            "normalized_email", name="pk_participant_email_aliases"
        ),
    )


def downgrade() -> None:
    op.drop_table("participant_email_aliases")
