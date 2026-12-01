import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.db.schema import (
    event_participations,
    events,
    participant_email_aliases,
    participants,
    survey_responses,
)
from app.ingestion.event_roster import cell_text, workbook_rows
from app.modules.participants.merges import lock_participants
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert

SHEET_HEADERS = (
    "행사 ID",
    "응답일",
    "Q1 만족도",
    "Q2 도움 정도",
    "Q3 추천 의향",
    "Q4 도움이 된 내용",
    "Q5 듣고 싶은 주제",
    "Q6 도입 검토",
    "Q7 연락 희망",
    "Q8 이메일",
)
QUESTIONS = tuple(f"q{number}" for number in range(1, 9))
ADOPTION = {"": None, "예": "yes", "검토 중": "considering", "아니오": "no"}
CONTACT = {"": None, "예": True, "아니오": False}


def import_survey_workbook(engine, path):
    rows = workbook_rows(path, SHEET_HEADERS, sheet_name="응답")
    entries = (
        (
            f"{path.name} {number}행",
            None,
            values[0],
            values[1],
            dict(zip(QUESTIONS, values[2:], strict=True)),
        )
        for number, values in rows
    )
    return _import_responses(engine, "file", entries)


def sync_simulated_sheet(engine, path):
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("가상 시트는 응답 객체로 이루어진 JSON 배열이어야 합니다.")
    entries = (
        (
            f"{path.name} {index}번째 응답",
            row.get("response_id"),
            row.get("event_id"),
            row.get("responded_at"),
            {key: row.get(key) for key in QUESTIONS},
        )
        for index, row in enumerate(rows, start=1)
    )
    return _import_responses(engine, "simulated_sheet", entries)


def _import_responses(engine, source_type, entries):
    counts = {"inserted": 0, "duplicates": 0, "contact_check": 0}
    occurrences = Counter()
    with engine.begin() as conn:
        lock_participants(conn)
        event_ids = set(conn.scalars(select(events.c.event_id)))
        for location, source_id, raw_event, raw_timestamp, answers in entries:
            try:
                values = _normalize_response(raw_event, raw_timestamp, answers)
                event_id = values["event_id"]
                if event_id not in event_ids:
                    raise ValueError(f"등록된 행사가 아닙니다 ({event_id}).")
                if source_type == "file":
                    digest = hashlib.sha256(
                        json.dumps(
                            values, ensure_ascii=False, sort_keys=True, default=str
                        ).encode()
                    ).hexdigest()
                    occurrences[event_id, digest] += 1
                    source_id = f"{digest}:{occurrences[event_id, digest]}"
                elif not isinstance(source_id, str) or not source_id.strip():
                    raise ValueError("가상 시트 응답 ID가 필요합니다.")
            except ValueError as exc:
                raise ValueError(f"{location}: {exc}") from exc

            participant_id, link_issue = _resolve_participant(
                conn, event_id, values["respondent_email"]
            )
            inserted = conn.scalar(
                insert(survey_responses)
                .values(
                    **values,
                    response_id=uuid4(),
                    source_type=source_type,
                    source_response_key=source_id.strip(),
                    participant_id=participant_id,
                    link_issue=link_issue,
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        survey_responses.c.event_id,
                        survey_responses.c.source_type,
                        survey_responses.c.source_response_key,
                    ]
                )
                .returning(survey_responses.c.response_id)
            )
            if inserted:
                counts["inserted"] += 1
                if values["contact_requested"] and link_issue == "missing_email":
                    counts["contact_check"] += 1
            else:
                counts["duplicates"] += 1
    return counts


def _normalize_response(raw_event, raw_timestamp, answers):
    event_id = cell_text(raw_event)
    timestamp = datetime.fromisoformat(cell_text(raw_timestamp))
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=ZoneInfo("Asia/Seoul"))

    for key, minimum, maximum in (("q1", 1, 5), ("q2", 1, 5), ("q3", 0, 10)):
        value = answers[key]
        if value is not None and (
            type(value) is not int or not minimum <= value <= maximum
        ):
            raise ValueError(
                f"{key.upper()}는 {minimum}~{maximum} 사이의 정수여야 합니다."
            )
    for key in QUESTIONS[3:]:
        if answers[key] is not None and not isinstance(answers[key], str):
            raise ValueError(f"{key.upper()}는 문자열이어야 합니다.")
    adoption, contact = cell_text(answers["q6"]), cell_text(answers["q7"])
    if adoption not in ADOPTION or contact not in CONTACT:
        raise ValueError("Q6 또는 Q7의 응답 값이 유효하지 않습니다.")
    return {
        "event_id": event_id,
        "responded_at": timestamp,
        "desired_topic": cell_text(answers["q5"]) or None,
        "adoption_intent": ADOPTION[adoption],
        "contact_requested": CONTACT[contact],
        "respondent_email": cell_text(answers["q8"]).lower() or None,
        "raw_answers": answers,
    }


def _resolve_participant(conn, event_id, email):
    if email is None:
        return None, "missing_email"
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return None, "invalid_email"
    alias = (
        select(participant_email_aliases.c.participant_id)
        .where(participant_email_aliases.c.normalized_email == email)
        .scalar_subquery()
    )
    participant_id = conn.execute(
        select(event_participations.c.participant_id)
        .join(participants)
        .where(
            event_participations.c.event_id == event_id,
            or_(
                participants.c.normalized_email == email,
                event_participations.c.participant_id == alias,
            ),
        )
    ).scalar_one_or_none()
    return (
        participant_id,
        None if participant_id is not None else "no_matching_participation",
    )
