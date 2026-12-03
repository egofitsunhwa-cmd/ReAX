import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from uuid import uuid4
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

from app.db.schema import (
    event_participations,
    events,
    participant_email_aliases,
    participants,
    survey_responses,
)
from app.ingestion.event_roster import cell_text, workbook_rows
from app.ingestion.report import ImportReport, standardized_workbook
from app.modules.participants.merges import lock_participants
from openpyxl.utils.exceptions import InvalidFileException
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


class SurveyValidationError(ValueError):
    def __init__(self, message, row=None):
        super().__init__(message)
        self.row = row


class AnswerError(ValueError):
    def __init__(self, message, question, value, kind="invalid"):
        super().__init__(message)
        self.field = question
        self.value = cell_text(value)
        self.kind = kind


def preview_survey_workbook(engine, source, *, source_name, include_standardized=False):
    """저장하지 않고, 확정했을 때의 건수와 오류 행을 계산합니다."""
    report = ImportReport(columns=SHEET_HEADERS, standardized_rows=[] if include_standardized else None)
    counts = import_survey_workbook(
        engine, source, source_name=source_name, report=report, dry_run=True
    )
    result = report.summary(succeeded=counts["inserted"], unchanged=counts["duplicates"])
    if report.standardized_rows is not None:
        result["standardized_xlsx"] = standardized_workbook(SHEET_HEADERS, report.standardized_rows, sheet_name="응답")
    return result


def import_survey_workbook(
    engine, source, *, source_name=None, report=None, dry_run=False
):
    """report를 넘기면 오류 행을 모으고 통과한 행만 저장합니다."""
    name = source_name or source.name
    rows = workbook_rows(source, SHEET_HEADERS, sheet_name="응답", source_name=name)
    entries = (
        (
            number,
            None,
            values[0],
            values[1],
            dict(zip(QUESTIONS, values[2:], strict=True)),
        )
        for number, values in rows
    )
    try:
        return _import_responses(engine, "file", entries, name, report, dry_run)
    except SurveyValidationError:
        raise
    except (BadZipFile, InvalidFileException, KeyError, OSError, ParseError) as exc:
        raise SurveyValidationError(
            f"{name}: 엑셀 통합 문서를 읽을 수 없습니다."
        ) from exc
    except ValueError as exc:
        raise SurveyValidationError(str(exc)) from exc


def sync_simulated_sheet(engine, path):
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("가상 시트는 응답 객체로 이루어진 JSON 배열이어야 합니다.")
    entries = (
        (
            index,
            row.get("response_id"),
            row.get("event_id"),
            row.get("responded_at"),
            {key: row.get(key) for key in QUESTIONS},
        )
        for index, row in enumerate(rows, start=1)
    )
    return _import_responses(engine, "simulated_sheet", entries, path.name)


def _import_responses(
    engine, source_type, entries, source_name, report=None, dry_run=False
):
    counts = {"inserted": 0, "duplicates": 0, "contact_check": 0}
    occurrences = Counter()
    with engine.connect() as conn, conn.begin() as transaction:
        lock_participants(conn)
        event_ids = set(conn.scalars(select(events.c.event_id)))
        for row, source_id, raw_event, raw_timestamp, answers in entries:
            try:
                values = _normalize_response(raw_event, raw_timestamp, answers)
                event_id = values["event_id"]
                if event_id not in event_ids:
                    raise AnswerError(
                        f"등록된 행사가 아닙니다 ({event_id}).", "행사 ID", event_id
                    )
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
                location = f"{row}행" if source_type == "file" else f"{row}번째 응답"
                message = f"{source_name} {location}: {exc}"
                if report is None:
                    raise SurveyValidationError(message, row) from exc
                report.add_issue(
                    row,
                    getattr(exc, "kind", "invalid"),
                    getattr(exc, "field", ""),
                    getattr(exc, "value", ""),
                    message,
                )
                continue

            if report is not None:
                if report.standardized_rows is not None:
                    report.standardized_rows.append((
                        event_id, values["responded_at"].isoformat(),
                        *(answers[key] for key in QUESTIONS[:5]),
                        cell_text(answers["q6"]), cell_text(answers["q7"]), values["respondent_email"],
                    ))
                for key, column, rule in (
                    ("q6", SHEET_HEADERS[7], "도입 검토 표준화"),
                    ("q7", SHEET_HEADERS[8], "연락 희망 표준화"),
                ):
                    answer = cell_text(answers[key])
                    report.add_mapping(column, answer, answer or "미응답", rule)

            participant_id, link_issue = resolve_participant(
                conn, event_id, values["respondent_email"]
            )
            needs_contact = (
                values["contact_requested"] and link_issue == "missing_email"
            )
            # 이미 저장된 응답도 연락처 확인 대상이면 계속 보여줍니다.
            if needs_contact and report is not None:
                report.contact_checks.append({"row": row, "event_id": event_id})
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
                if needs_contact:
                    counts["contact_check"] += 1
            else:
                counts["duplicates"] += 1
        if dry_run:
            transaction.rollback()
    return counts


def _normalize_response(raw_event, raw_timestamp, answers):
    event_id = cell_text(raw_event)
    try:
        timestamp = datetime.fromisoformat(cell_text(raw_timestamp))
    except ValueError as exc:
        raise AnswerError(str(exc), "응답일", raw_timestamp) from exc
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=ZoneInfo("Asia/Seoul"))

    for key, minimum, maximum in (("q1", 1, 5), ("q2", 1, 5), ("q3", 0, 10)):
        value = answers[key]
        if value is not None and (
            type(value) is not int or not minimum <= value <= maximum
        ):
            raise AnswerError(
                f"{key.upper()}는 {minimum}~{maximum} 사이의 정수여야 합니다.",
                key.upper(),
                value,
            )
    for key in QUESTIONS[3:]:
        if answers[key] is not None and not isinstance(answers[key], str):
            raise AnswerError(
                f"{key.upper()}는 문자열이어야 합니다.", key.upper(), answers[key]
            )
    adoption, contact = cell_text(answers["q6"]), cell_text(answers["q7"])
    if adoption not in ADOPTION or contact not in CONTACT:
        index, value = (7, adoption) if adoption not in ADOPTION else (8, contact)
        raise AnswerError(
            "Q6 또는 Q7의 응답 값이 유효하지 않습니다.",
            SHEET_HEADERS[index],
            value,
            kind="unknown_value",
        )
    return {
        "event_id": event_id,
        "responded_at": timestamp,
        "desired_topic": cell_text(answers["q5"]) or None,
        "adoption_intent": ADOPTION[adoption],
        "contact_requested": CONTACT[contact],
        "respondent_email": cell_text(answers["q8"]).lower() or None,
        "raw_answers": answers,
    }


def resolve_participant(conn, event_id, email):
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
