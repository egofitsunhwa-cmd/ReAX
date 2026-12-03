from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

AttendanceStatus = Literal["attended", "absent", "unknown"]
ConsentStatus = Literal["opted_in", "opted_out", "unknown"]
AdoptionIntent = Literal["yes", "considering", "no"]


class EventDetail(BaseModel):
    event_id: str
    name: str
    event_type: str
    event_format: Literal["오프라인", "온라인"] | None = None
    event_date: date
    ended_at: datetime | None
    materials_url: str | None
    survey_url: str | None
    reported_application_count: int | None
    reported_attendance_count: int | None
    applications: int
    attended: int
    absent: int
    unknown: int


class Attendee(BaseModel):
    participant_id: UUID
    name: str
    email: str


class Participation(BaseModel):
    participation_id: UUID
    event_id: str
    event_name: str
    event_date: date
    participant_id: UUID
    attendance_status: AttendanceStatus
    pre_event_question: str | None
    consent_status: ConsentStatus | None
    consent_raw_value: str | None


class SurveySummary(BaseModel):
    response_id: UUID
    event_id: str
    responded_at: datetime
    desired_topic: str | None
    adoption_intent: AdoptionIntent | None
    contact_requested: bool | None


class HistoricalContact(BaseModel):
    contact_id: UUID
    event_id: str
    contact_date: date
    method: str
    message: str
    outcome: str
    author_id: str | None


class FieldNote(BaseModel):
    note_id: UUID
    event_id: str
    participant_id: UUID
    author_id: str
    recorded_at: datetime
    message: str
    commitment: str | None


class RecentFieldNote(BaseModel):
    note_id: UUID
    event_id: str
    participant_id: UUID
    participant_name: str
    author_id: str
    recorded_at: datetime
    message: str


class ParticipantDetail(Attendee):
    company_name_raw: str | None
    company_name_normalized: str | None
    job_title: str | None
    company_size: str | None
    acquisition_source: str | None
    updated_at: datetime
    current_consent: ConsentStatus | None
    consent_conflict: bool
    consent_event_id: str | None
    merged_profile_count: int
    participations: list[Participation]
    survey_responses: list[SurveySummary]
    historical_contacts: list[HistoricalContact]
    field_notes: list[FieldNote]
    # B(ai-engine): 누적 관심사 프로필(관심사 항목 + 판단 근거). 아직 분석 전이면 null
    interest_profile: dict | None = None


class ParticipationSummary(BaseModel):
    event_id: str
    attendance_status: AttendanceStatus


class LastContact(BaseModel):
    contact_date: date
    method: str


class ParticipantListItem(Attendee):
    company_name_normalized: str | None
    company_size: str | None = None
    job_title: str | None
    updated_at: datetime
    current_consent: ConsentStatus | None
    consent_conflict: bool
    participations: list[ParticipationSummary]
    last_contact: LastContact | None


class UnlinkedSurvey(BaseModel):
    response_id: UUID
    event_id: str
    responded_at: datetime
    respondent_email: str | None
    link_issue: str | None


class UnlinkedSurveyAnswers(UnlinkedSurvey):
    raw_answers: dict[str, str | int | None]


class RosterImportResult(BaseModel):
    processed: int
    inserted: int
    updated: int
    unchanged: int
    event: EventDetail


class SurveyImportResult(BaseModel):
    inserted: int
    duplicates: int
    contact_check: int


class ImportIssue(BaseModel):
    row: int
    kind: Literal["invalid", "unknown_value", "duplicate"]
    field: str
    value: str
    message: str


class Standardization(BaseModel):
    field: str
    original: str
    standard: str
    rule: str


class ImportContactCheck(BaseModel):
    row: int
    event_id: str


class ImportPreview(BaseModel):
    total: int
    succeeded: int
    failed: int
    duplicates: int
    needs_review: int
    template: str | None
    matched_columns: int
    standardizations: list[Standardization]
    issues: list[ImportIssue]
    contact_checks: list[ImportContactCheck]
    standardized_xlsx: str | None = None
    link_review_count: int | None = None


class ContactCheckItem(BaseModel):
    response_id: UUID
    event_id: str
    responded_at: datetime
    desired_topic: str | None
    adoption_intent: AdoptionIntent | None
    source_type: Literal["file", "simulated_sheet"]
    link_issue: Literal["missing_email"]
    status: Literal["연락처 확인 필요"]


class RosterContactCheckItem(BaseModel):
    check_id: UUID
    event_id: str
    name: str
    company: str | None
    job_title: str | None
    attendance_status: AttendanceStatus
    consent_status: ConsentStatus


class ManagedContactCheckItem(BaseModel):
    response_id: UUID
    event_id: str
    respondent_email: str | None
    contact_confirmed_at: datetime | None


class ContactEmailUpdate(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)]


class FieldNoteUpdate(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class FieldNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    commitment: str | None = None


class MergeCandidateParticipant(Attendee):
    company_name_normalized: str


class MergeCandidate(BaseModel):
    status: Literal["확인 필요"]
    participants: tuple[MergeCandidateParticipant, MergeCandidateParticipant]


class ParticipantMergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_id: UUID
    second_id: UUID
    keep_representative_event_records: bool = False


class ParticipantMergeResult(BaseModel):
    participant_id: UUID
    previous_participant_id: UUID
