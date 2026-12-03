import hashlib
import json
import re
from collections import Counter
from datetime import date, datetime
from uuid import uuid4
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from app.db.schema import (
    consent_records,
    event_participations,
    events,
    participant_email_aliases,
    participants,
    roster_contact_checks,
)
from app.ingestion.report import ImportReport, standardized_workbook
from app.modules.participants.merges import lock_participants
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert

ROSTER_HEADERS = (
    ("이름", "회사", "직함", "이메일", "사전 질문", "참석", "마케팅 수신 동의"),
    ("성함", "소속", "직책", "메일 주소", "궁금한 점", "출석여부", "뉴스레터 수신"),
    ("신청자명", "회사명", "직급/직책", "E-mail", "질문사항", "출석", "수신동의 여부"),
)
COMPANY_SIZE_HEADER = "회사 규모"
ATTENDANCE = (
    dict.fromkeys(("참석", "출석", "O"), "attended")
    | dict.fromkeys(("불참", "결석", "X"), "absent")
    | {"": "unknown"}
)
CONSENT = dict.fromkeys(("동의", "Y", "예"), "opted_in") | dict.fromkeys(
    ("미동의", "N", "아니오"), "opted_out"
)
COMPANY_MARKER = re.compile(r"\(주\)|㈜|주식회사")
ATTENDANCE_LABELS = {"attended": "참석", "absent": "불참", "unknown": "미확정"}
CONSENT_LABELS = {"opted_in": "동의", "opted_out": "미동의"}
COMPANY_EXAMPLES = 3


class RosterValidationError(ValueError):
    def __init__(self, message, row=None, *, kind="invalid", field="", value=""):
        super().__init__(message)
        self.row = row
        self.kind = kind
        self.field = field
        self.value = value


def workbook_rows(
    source, *header_options, sheet_name=None, source_name=None, matched=None, optional_columns=()
):
    name = source_name or source.name
    workbook = load_workbook(source, read_only=True, data_only=True)
    try:
        if sheet_name is not None and sheet_name not in workbook.sheetnames:
            raise ValueError(f"{name}: {sheet_name} 시트를 찾을 수 없습니다.")
        worksheet = workbook[sheet_name] if sheet_name else workbook.active
        if worksheet is None:
            raise ValueError(f"{name}: 읽을 수 있는 워크시트가 없습니다.")
        rows = worksheet.values
        headers = next(rows, ())
        columns = next(
            (option for option in header_options if set(option) <= set(headers)), None
        )
        if columns is None:
            raise ValueError(f"{name}: 지원되는 양식의 필수 열을 확인해 주세요.")
        columns += tuple(column for column in optional_columns if column in headers)
        if matched is not None:
            matched.append(columns)
        for row_number, row in enumerate(rows, start=2):
            if any(value is not None for value in row):
                record = dict(zip(headers, row, strict=True))
                yield row_number, tuple(record[column] for column in columns)
    finally:
        workbook.close()


def cell_text(value):
    return str(value).strip() if value is not None else ""


def normalize_company(value):
    return COMPANY_MARKER.sub("", value).strip()


def load_event(path, event_id):
    headers = ("행사 ID", "행사명", "개최일", "유형", "신청 인원", "참석 인원")
    matches = [
        row for _, row in workbook_rows(path, headers) if cell_text(row[0]) == event_id
    ]
    if len(matches) != 1:
        raise ValueError(f"{path.name}: 행사 ID {event_id}의 행이 한 건이어야 합니다.")
    _, name, raw_date, event_type, applications, attendees = matches[0]
    if isinstance(raw_date, datetime):
        event_date = raw_date.date()
    else:
        event_date = date.fromisoformat(cell_text(raw_date))
    name, event_type = cell_text(name), cell_text(event_type)
    if not name or not event_type:
        raise ValueError(f"{path.name}: 행사명과 유형을 입력해야 합니다.")
    return {
        "event_id": event_id,
        "name": name,
        "event_type": event_type,
        "event_date": event_date,
        "reported_application_count": applications,
        "reported_attendance_count": attendees,
    }


def load_roster(source, *, source_name=None, report=None):
    """report를 넘기면 오류 행을 모으고 통과한 행만 돌려줍니다."""
    name = source_name or source.name
    try:
        return _parse_roster(source, name, report)
    except RosterValidationError:
        raise
    except (BadZipFile, InvalidFileException, KeyError, OSError, ParseError) as exc:
        raise RosterValidationError(
            f"{name}: 엑셀 통합 문서를 읽을 수 없습니다."
        ) from exc
    except ValueError as exc:
        raise RosterValidationError(str(exc)) from exc


def _check_row(values, columns, roster, location, row_number):
    name, _, _, email, _, attendance, consent = values
    valid_email = re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
    if not name or (email and not valid_email):
        index = 0 if not name else 3
        raise RosterValidationError(
            f"{location}: 이름 또는 이메일이 유효하지 않습니다.",
            row_number,
            field=columns[index],
            value=values[index],
        )
    if email.lower() in roster:
        raise RosterValidationError(
            f"{location}: 동일한 이메일이 명단에 여러 번 나옵니다.",
            row_number,
            kind="duplicate",
            field=columns[3],
            value=email,
        )
    if attendance not in ATTENDANCE or consent not in CONSENT:
        index = 5 if attendance not in ATTENDANCE else 6
        raise RosterValidationError(
            f"{location}: 참석 또는 수신 동의 값이 유효하지 않습니다.",
            row_number,
            kind="unknown_value",
            field=columns[index],
            value=values[index],
        )


def _parse_roster(source, source_name, report):
    roster = {}
    matched = []
    companies = set()
    missing_email_counts = Counter()
    for row_number, row in workbook_rows(
        source, *ROSTER_HEADERS, source_name=source_name, matched=matched,
        optional_columns=(COMPANY_SIZE_HEADER,),
    ):
        required_count = len(ROSTER_HEADERS[0])
        values = tuple(map(cell_text, row[:required_count]))
        name, company, title, email, question, attendance, consent = values
        company_size = cell_text(row[required_count]) if len(row) > required_count else ""
        columns = matched[0]
        normalized_email = email.lower()
        location = f"{source_name} {row_number}행"
        try:
            _check_row(values, columns, roster, location, row_number)
        except RosterValidationError as exc:
            if report is None:
                raise
            report.add_issue(row_number, exc.kind, exc.field, exc.value, str(exc))
            continue
        company_normalized = normalize_company(company)
        if report is not None:
            report.add_mapping(
                columns[5],
                attendance,
                ATTENDANCE_LABELS[ATTENDANCE[attendance]],
                "참석 표준화",
            )
            report.add_mapping(
                columns[6], consent, CONSENT_LABELS[CONSENT[consent]], "동의 표준화"
            )
            if company != company_normalized and (
                company in companies or len(companies) < COMPANY_EXAMPLES
            ):
                companies.add(company)
                report.add_mapping(
                    columns[1],
                    company,
                    company_normalized,
                    "회사명 정규화",
                )
        key = normalized_email
        if not normalized_email:
            fingerprint = hashlib.sha256(json.dumps((*values, company_size), ensure_ascii=False).encode()).hexdigest()
            missing_email_counts[fingerprint] += 1
            key = f"{fingerprint}:{missing_email_counts[fingerprint]}"
        roster[key] = (
            row_number,
            {
                "name": name,
                "email": email,
                "normalized_email": normalized_email,
                "company_name_raw": company or None,
                "company_name_normalized": company_normalized or None,
                "job_title": title or None,
                **({"company_size": company_size} if company_size else {}),
            },
            {
                "attendance_status": ATTENDANCE[attendance],
                "pre_event_question": question or None,
            },
            {"consent_status": CONSENT[consent], "raw_value": consent},
        )
    if report is not None and matched:
        report.columns = matched[0]
        report.template = "ABC"[ROSTER_HEADERS.index(matched[0][:len(ROSTER_HEADERS[0])])]
    if not roster and (report is None or not report.issues):
        raise RosterValidationError(f"{source_name}: 등록할 참가자가 없습니다.")
    return roster


def preview_roster(engine, event_id, source, *, source_name, include_standardized=False):
    """실제 저장 과정을 실행한 뒤 되돌려, 확정했을 때의 건수를 계산합니다."""
    report = ImportReport()
    roster = load_roster(source, source_name=source_name, report=report)
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            lock_participants(conn)
            counts = save_roster(conn, event_id, roster, source_name, report=report)
        finally:
            transaction.rollback()
    result = report.summary(
        succeeded=counts["inserted"] + counts["updated"],
        unchanged=counts["unchanged"],
    )
    if include_standardized:
        rejected_rows = {issue["row"] for issue in report.issues}
        rows = (
            (
                profile["name"], profile["company_name_normalized"], profile["job_title"],
                profile["normalized_email"], participation["pre_event_question"],
                {"attended": "참석", "absent": "불참", "unknown": ""}[participation["attendance_status"]],
                {"opted_in": "동의", "opted_out": "미동의", "unknown": ""}[consent["consent_status"]],
                profile.get("company_size"),
            )
            for number, profile, participation, consent in roster.values()
            if number not in rejected_rows
        )
        result["standardized_xlsx"] = standardized_workbook((*ROSTER_HEADERS[0], COMPANY_SIZE_HEADER), rows, sheet_name="참가자 명단")
    return result


def import_roster(engine, event_file, roster_file, event_id, event_details):
    event = load_event(event_file, event_id)
    event.update(event_details)
    roster = load_roster(roster_file)
    with engine.begin() as conn:
        lock_participants(conn)
        conn.execute(
            insert(events)
            .values(event)
            .on_conflict_do_update(
                index_elements=[events.c.event_id],
                set_={key: value for key, value in event.items() if key != "event_id"},
            )
        )
        save_roster(conn, event_id, roster, roster_file.name)
    return event


def save_roster(conn, event_id, roster, source_name, *, report=None):
    """report를 넘기면 병합 참가자의 중복 행을 건너뛰고 기록합니다."""
    counts = {"processed": len(roster), "inserted": 0, "updated": 0, "unchanged": 0}
    event_date = conn.scalar(
        select(events.c.event_date).where(events.c.event_id == event_id)
    )
    imported_ids = set()
    for key, (row_number, profile, participation, consent) in sorted(roster.items()):
        email = profile["normalized_email"]
        if not email:
            pending = roster_contact_checks.c
            inserted = conn.scalar(
                insert(roster_contact_checks).values(
                    check_id=uuid4(), event_id=event_id, source_key=key,
                    profile=profile, participation=participation, consent=consent,
                ).on_conflict_do_nothing(index_elements=[pending.event_id, pending.source_key]).returning(pending.check_id)
            )
            counts["inserted" if inserted else "unchanged"] += 1
            continue
        participant_id = conn.scalar(
            select(participant_email_aliases.c.participant_id).where(
                participant_email_aliases.c.normalized_email == email
            )
        )
        is_alias = participant_id is not None
        profile_changed = False
        savepoint = conn.begin_nested()
        if not is_alias:
            participant_id, profile_changed = upsert_profile(
                conn, profile, event_date, event_id
            )
        identity = {"event_id": event_id, "participant_id": participant_id}
        existing = conn.scalar(
            select(event_participations.c.participation_id).filter_by(**identity)
        )
        if is_alias and existing is not None:
            counts["unchanged"] += 1
            savepoint.commit()
            continue
        if participant_id in imported_ids:
            message = (
                f"{source_name} {row_number}행: 병합된 참가자의 명단 행이 중복됩니다."
            )
            if report is None:
                raise RosterValidationError(message, row_number)
            savepoint.rollback()
            counts["processed"] -= 1
            report.add_issue(row_number, "duplicate", "이메일", email, message)
            continue
        imported_ids.add(participant_id)
        participation_changed = _save_roster_record(
            conn,
            event_participations,
            identity,
            participation,
            participation_id=uuid4(),
        )
        consent_changed = _save_roster_record(conn, consent_records, identity, consent)
        if existing is None:
            counts["inserted"] += 1
        elif profile_changed or participation_changed or consent_changed:
            counts["updated"] += 1
        else:
            counts["unchanged"] += 1
        savepoint.commit()
    return counts


def _save_roster_record(conn, table, identity, values, **insert_only):
    statement = insert(table).values(**identity, **values, **insert_only)
    result = conn.scalar(
        statement.on_conflict_do_update(
            index_elements=[table.c.event_id, table.c.participant_id],
            set_=values,
            where=or_(
                *(table.c[key].is_distinct_from(value) for key, value in values.items())
            ),
        ).returning(table.c.participant_id)
    )
    return result is not None


def upsert_profile(conn, profile, event_date, event_id):
    upsert = insert(participants).values(participant_id=uuid4(), **profile)
    changed = or_(
        *(
            participants.c[key].is_distinct_from(value)
            for key, value in profile.items()
            if key != "normalized_email"
        )
    )
    has_later_participation = (
        select(event_participations.c.participation_id)
        .join(events)
        .where(
            event_participations.c.participant_id == participants.c.participant_id,
            tuple_(events.c.event_date, events.c.event_id) > (event_date, event_id),
        )
        .exists()
    )
    participant_id = conn.execute(
        upsert.on_conflict_do_update(
            index_elements=[participants.c.normalized_email],
            set_={
                **{
                    key: value
                    for key, value in profile.items()
                    if key != "normalized_email"
                },
                "updated_at": func.now(),
            },
            where=changed & ~has_later_participation,
        ).returning(participants.c.participant_id)
    ).scalar_one_or_none()
    profile_changed = participant_id is not None
    if not profile_changed:
        participant_id = conn.execute(
            participants.select()
            .with_only_columns(participants.c.participant_id)
            .where(participants.c.normalized_email == profile["normalized_email"])
        ).scalar_one()
    return participant_id, profile_changed
