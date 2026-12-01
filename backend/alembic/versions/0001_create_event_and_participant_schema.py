"""create event and participant schema"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("materials_url", sa.Text(), nullable=True),
        sa.Column("survey_url", sa.Text(), nullable=True),
        sa.Column("reported_application_count", sa.Integer(), nullable=True),
        sa.Column("reported_attendance_count", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "reported_application_count >= 0 AND reported_attendance_count >= 0",
            name=op.f("ck_events_nonnegative_counts"),
        ),
        sa.PrimaryKeyConstraint("event_id", name=op.f("pk_events")),
    )
    op.create_table(
        "participants",
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("normalized_email", sa.Text(), nullable=False),
        sa.Column("company_name_raw", sa.Text(), nullable=True),
        sa.Column("company_name_normalized", sa.Text(), nullable=True),
        sa.Column("job_title", sa.Text(), nullable=True),
        sa.Column("company_size", sa.Text(), nullable=True),
        sa.Column("acquisition_source", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "normalized_email <> '' AND normalized_email = lower(btrim(email))",
            name=op.f("ck_participants_normalized_email"),
        ),
        sa.PrimaryKeyConstraint("participant_id", name=op.f("pk_participants")),
        sa.UniqueConstraint(
            "normalized_email", name=op.f("uq_participants_normalized_email")
        ),
    )
    op.create_table(
        "event_participations",
        sa.Column("participation_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column(
            "attendance_status", sa.Text(), server_default="unknown", nullable=False
        ),
        sa.Column("pre_event_question", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "attendance_status IN ('attended', 'absent', 'unknown')",
            name=op.f("ck_event_participations_attendance_status"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            name=op.f("fk_event_participations_event_id"),
        ),
        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["participants.participant_id"],
            name=op.f("fk_event_participations_participant_id"),
        ),
        sa.PrimaryKeyConstraint(
            "participation_id", name=op.f("pk_event_participations")
        ),
        sa.UniqueConstraint(
            "event_id",
            "participant_id",
            name=op.f("uq_event_participations_event_id_participant_id"),
        ),
    )
    op.create_table(
        "participant_aliases",
        sa.Column("previous_participant_id", sa.Uuid(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "previous_participant_id <> participant_id",
            name=op.f("ck_participant_aliases_distinct_ids"),
        ),
        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["participants.participant_id"],
            name=op.f("fk_participant_aliases_participant_id"),
        ),
        sa.PrimaryKeyConstraint(
            "previous_participant_id", name=op.f("pk_participant_aliases")
        ),
    )
    op.create_table(
        "consent_records",
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("consent_status", sa.Text(), nullable=False),
        sa.Column("raw_value", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "consent_status IN ('opted_in', 'opted_out', 'unknown')",
            name=op.f("ck_consent_records_consent_status"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "participant_id"],
            ["event_participations.event_id", "event_participations.participant_id"],
            name=op.f("fk_consent_records_event_id_participant_id"),
        ),
        sa.PrimaryKeyConstraint(
            "event_id", "participant_id", name=op.f("pk_consent_records")
        ),
    )
    op.create_table(
        "survey_responses",
        sa.Column("response_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("desired_topic", sa.Text(), nullable=True),
        sa.Column("adoption_intent", sa.Text(), nullable=True),
        sa.Column("contact_requested", sa.Boolean(), nullable=True),
        sa.Column("respondent_email", sa.Text(), nullable=True),
        sa.Column(
            "raw_answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("source_response_key", sa.Text(), nullable=False),
        sa.Column("link_issue", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "adoption_intent IN ('yes', 'considering', 'no')",
            name=op.f("ck_survey_responses_adoption_intent"),
        ),
        sa.CheckConstraint(
            "source_type IN ('file', 'simulated_sheet')",
            name=op.f("ck_survey_responses_source_type"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "participant_id"],
            ["event_participations.event_id", "event_participations.participant_id"],
            name=op.f("fk_survey_responses_event_id_participant_id"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"], ["events.event_id"], name=op.f("fk_survey_responses_event_id")
        ),
        sa.PrimaryKeyConstraint("response_id", name=op.f("pk_survey_responses")),
        sa.UniqueConstraint(
            "event_id",
            "source_type",
            "source_response_key",
            name=op.f("uq_survey_responses_event_id_source_type_source_response_key"),
        ),
    )


def downgrade() -> None:
    op.drop_table("survey_responses")
    op.drop_table("consent_records")
    op.drop_table("participant_aliases")
    op.drop_table("event_participations")
    op.drop_table("participants")
    op.drop_table("events")
