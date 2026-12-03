import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
    }
)

events = sa.Table(
    "events",
    metadata,
    sa.Column("event_id", sa.Text, primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("event_type", sa.Text, nullable=False),
    sa.Column("event_format", sa.Text),
    sa.Column("event_date", sa.Date, nullable=False),
    sa.Column("ended_at", sa.DateTime(timezone=True)),
    sa.Column("materials_url", sa.Text),
    sa.Column("survey_url", sa.Text),
    sa.Column("reported_application_count", sa.Integer),
    sa.Column("reported_attendance_count", sa.Integer),
    sa.CheckConstraint("event_format IN ('오프라인', '온라인')", name="event_format"),
    sa.CheckConstraint(
        "reported_application_count >= 0 AND reported_attendance_count >= 0",
        name="nonnegative_counts",
    ),
)

participants = sa.Table(
    "participants",
    metadata,
    sa.Column("participant_id", sa.Uuid, primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("email", sa.Text, nullable=False),
    sa.Column("normalized_email", sa.Text, nullable=False, unique=True),
    sa.Column("company_name_raw", sa.Text),
    sa.Column("company_name_normalized", sa.Text),
    sa.Column("job_title", sa.Text),
    sa.Column("company_size", sa.Text),
    sa.Column("acquisition_source", sa.Text),
    sa.Column(
        "updated_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.CheckConstraint(
        "normalized_email <> '' AND normalized_email = lower(btrim(email))",
        name="normalized_email",
    ),
)

participant_aliases = sa.Table(
    "participant_aliases",
    metadata,
    sa.Column("previous_participant_id", sa.Uuid, primary_key=True),
    sa.Column(
        "participant_id", sa.ForeignKey("participants.participant_id"), nullable=False
    ),
    sa.CheckConstraint(
        "previous_participant_id <> participant_id", name="distinct_ids"
    ),
)

event_participations = sa.Table(
    "event_participations",
    metadata,
    sa.Column("participation_id", sa.Uuid, primary_key=True),
    sa.Column("event_id", sa.ForeignKey("events.event_id"), nullable=False),
    sa.Column(
        "participant_id", sa.ForeignKey("participants.participant_id"), nullable=False
    ),
    sa.Column("attendance_status", sa.Text, nullable=False, server_default="unknown"),
    sa.Column("pre_event_question", sa.Text),
    sa.UniqueConstraint("event_id", "participant_id"),
    sa.CheckConstraint(
        "attendance_status IN ('attended', 'absent', 'unknown')",
        name="attendance_status",
    ),
)

roster_contact_checks = sa.Table(
    "roster_contact_checks",
    metadata,
    sa.Column("check_id", sa.Uuid, primary_key=True),
    sa.Column("event_id", sa.ForeignKey("events.event_id"), nullable=False),
    sa.Column("source_key", sa.Text, nullable=False),
    sa.Column("profile", JSONB, nullable=False),
    sa.Column("participation", JSONB, nullable=False),
    sa.Column("consent", JSONB, nullable=False),
    sa.Column("resolved_at", sa.DateTime(timezone=True)),
    sa.UniqueConstraint("event_id", "source_key"),
)

consent_records = sa.Table(
    "consent_records",
    metadata,
    sa.Column("event_id", sa.Text, primary_key=True),
    sa.Column("participant_id", sa.Uuid, primary_key=True),
    sa.Column("consent_status", sa.Text, nullable=False),
    sa.Column("raw_value", sa.Text),
    sa.ForeignKeyConstraint(
        ["event_id", "participant_id"],
        ["event_participations.event_id", "event_participations.participant_id"],
    ),
    sa.CheckConstraint(
        "consent_status IN ('opted_in', 'opted_out', 'unknown')", name="consent_status"
    ),
)

survey_responses = sa.Table(
    "survey_responses",
    metadata,
    sa.Column("response_id", sa.Uuid, primary_key=True),
    sa.Column("event_id", sa.ForeignKey("events.event_id"), nullable=False),
    sa.Column("participant_id", sa.Uuid),
    sa.Column("responded_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("desired_topic", sa.Text),
    sa.Column("adoption_intent", sa.Text),
    sa.Column("contact_requested", sa.Boolean),
    sa.Column("respondent_email", sa.Text),
    sa.Column("contact_confirmed_at", sa.DateTime(timezone=True)),
    sa.Column("raw_answers", JSONB, nullable=False),
    sa.Column("source_type", sa.Text, nullable=False),
    sa.Column("source_response_key", sa.Text, nullable=False),
    sa.Column("link_issue", sa.Text),
    sa.UniqueConstraint("event_id", "source_type", "source_response_key"),
    sa.ForeignKeyConstraint(
        ["event_id", "participant_id"],
        ["event_participations.event_id", "event_participations.participant_id"],
    ),
    sa.CheckConstraint(
        "adoption_intent IN ('yes', 'considering', 'no')", name="adoption_intent"
    ),
    sa.CheckConstraint(
        "source_type IN ('file', 'simulated_sheet')", name="source_type"
    ),
)

participant_email_aliases = sa.Table(
    "participant_email_aliases",
    metadata,
    sa.Column("normalized_email", sa.Text, primary_key=True),
    sa.Column(
        "participant_id", sa.ForeignKey("participants.participant_id"), nullable=False
    ),
)

historical_contacts = sa.Table(
    "historical_contacts",
    metadata,
    sa.Column("contact_id", sa.Uuid, primary_key=True),
    sa.Column("event_id", sa.ForeignKey("events.event_id"), nullable=False),
    sa.Column("participant_id", sa.ForeignKey("participants.participant_id")),
    sa.Column("source_key", sa.Text, nullable=False, unique=True),
    sa.Column("source_name", sa.Text, nullable=False),
    sa.Column("source_company", sa.Text, nullable=False),
    sa.Column("normalized_company", sa.Text, nullable=False),
    sa.Column("contact_date", sa.Date, nullable=False),
    sa.Column("method", sa.Text, nullable=False),
    sa.Column("message", sa.Text, nullable=False),
    sa.Column("outcome", sa.Text, nullable=False),
    sa.Column("author_id", sa.Text),
)

field_notes = sa.Table(
    "field_notes",
    metadata,
    sa.Column("note_id", sa.Uuid, primary_key=True),
    sa.Column("event_id", sa.ForeignKey("events.event_id"), nullable=False),
    sa.Column(
        "participant_id", sa.ForeignKey("participants.participant_id"), nullable=False
    ),
    sa.Column("author_id", sa.Text, nullable=False),
    sa.Column(
        "recorded_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.Column("message", sa.Text, nullable=False),
    sa.Column("commitment", sa.Text),
    sa.CheckConstraint(
        "btrim(author_id) <> '' AND btrim(message) <> ''", name="nonblank_fields"
    ),
)
