"""add historical contacts and field notes"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "field_notes",
        sa.Column("note_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Text(), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("commitment", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "btrim(author_id) <> '' AND btrim(message) <> ''",
            name=op.f("ck_field_notes_nonblank_fields"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"], ["events.event_id"], name=op.f("fk_field_notes_event_id")
        ),
        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["participants.participant_id"],
            name=op.f("fk_field_notes_participant_id"),
        ),
        sa.PrimaryKeyConstraint("note_id", name=op.f("pk_field_notes")),
    )
    op.create_table(
        "historical_contacts",
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=True),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("source_name", sa.Text(), nullable=False),
        sa.Column("source_company", sa.Text(), nullable=False),
        sa.Column("normalized_company", sa.Text(), nullable=False),
        sa.Column("contact_date", sa.Date(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("author_id", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            name=op.f("fk_historical_contacts_event_id"),
        ),
        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["participants.participant_id"],
            name=op.f("fk_historical_contacts_participant_id"),
        ),
        sa.PrimaryKeyConstraint("contact_id", name=op.f("pk_historical_contacts")),
        sa.UniqueConstraint(
            "source_key", name=op.f("uq_historical_contacts_source_key")
        ),
    )


def downgrade() -> None:
    op.drop_table("historical_contacts")
    op.drop_table("field_notes")
