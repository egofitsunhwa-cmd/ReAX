"""참가자 목록과 미연결 설문 조회. TEST_DATABASE_URL의 빈 테스트 DB에서만 실행합니다."""

import os
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from app.db.schema import (
    consent_records,
    event_participations,
    events,
    field_notes,
    metadata,
    participants,
    survey_responses,
)
from app.modules.interactions.records import recent_field_notes
from app.modules.participants.queries import participant_detail, participant_list
from app.modules.surveys.queries import contact_check_queue, unlinked_responses
from sqlalchemy import create_engine

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL 없음")


@pytest.fixture
def conn():
    engine = create_engine(DATABASE_URL)
    metadata.drop_all(engine)
    metadata.create_all(engine)
    with engine.connect() as connection:
        yield connection
    metadata.drop_all(engine)
    engine.dispose()


def test_current_consent_follows_latest_event_and_flags_conflict(conn):
    person = uuid4()
    conn.execute(
        participants.insert().values(
            participant_id=person,
            name="가",
            email="a@example.com",
            normalized_email="a@example.com",
        )
    )
    for event_id, month, status in (("T01", 1, "opted_in"), ("T02", 2, "opted_out")):
        conn.execute(
            events.insert().values(
                event_id=event_id,
                name=event_id,
                event_type="세미나",
                event_date=date(2026, month, 1),
            )
        )
        identity = {"event_id": event_id, "participant_id": person}
        conn.execute(
            event_participations.insert().values(
                **identity, participation_id=uuid4(), attendance_status="attended"
            )
        )
        conn.execute(consent_records.insert().values(**identity, consent_status=status))

    (item,) = participant_list(conn)
    assert (item["current_consent"], item["consent_conflict"]) == ("opted_out", True)
    assert [row["event_id"] for row in item["participations"]] == ["T02", "T01"]
    assert item["last_contact"] is None
    assert participant_detail(conn, participant_id=person)["merged_profile_count"] == 0


def test_recent_field_notes_are_newest_first_with_participant_names(conn):
    person = uuid4()
    conn.execute(
        participants.insert().values(
            participant_id=person,
            name="나",
            email="b@example.com",
            normalized_email="b@example.com",
        )
    )
    conn.execute(
        events.insert().values(
            event_id="T01", name="T", event_type="세미나", event_date=date(2026, 1, 1)
        )
    )
    for index, message in enumerate(("첫째", "둘째", "셋째")):
        conn.execute(
            field_notes.insert().values(
                note_id=uuid4(),
                event_id="T01",
                participant_id=person,
                author_id="a",
                message=message,
                recorded_at=datetime(2026, 1, 2, 9 + index, tzinfo=UTC),
            )
        )

    notes = recent_field_notes(conn, limit=2)
    assert [note["message"] for note in notes] == ["셋째", "둘째"]
    assert notes[0]["participant_name"] == "나"


def test_unlinked_surveys_exclude_the_contact_check_queue(conn):
    conn.execute(
        events.insert().values(
            event_id="T01", name="T", event_type="세미나", event_date=date(2026, 1, 1)
        )
    )
    cases = (
        ("check", True, "missing_email"),
        ("quiet", False, "missing_email"),
        ("blank", None, "missing_email"),
        ("wrong", True, "no_matching_participation"),
    )
    for key, contact, issue in cases:
        conn.execute(
            survey_responses.insert().values(
                response_id=uuid4(),
                event_id="T01",
                responded_at=date(2026, 1, 2),
                contact_requested=contact,
                raw_answers={},
                source_type="file",
                source_response_key=key,
                link_issue=issue,
            )
        )

    checks = {row["response_id"] for row in contact_check_queue(conn)}
    unlinked = {row["response_id"] for row in unlinked_responses(conn)}
    assert (len(checks), len(unlinked)) == (1, 3)
    assert checks.isdisjoint(unlinked)
