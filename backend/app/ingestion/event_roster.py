import re
from datetime import date, datetime
from uuid import uuid4

from app.db.schema import (
    consent_records,
    event_participations,
    events,
    participant_email_aliases,
    participants,
)
from app.modules.participants.merges import lock_participants
from openpyxl import load_workbook
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

ROSTER_HEADERS = (
    ("이름", "회사", "직함", "이메일", "사전 질문", "참석", "마케팅 수신 동의"),
    ("성함", "소속", "직책", "메일 주소", "궁금한 점", "출석여부", "뉴스레터 수신"),
    ("신청자명", "회사명", "직급/직책", "E-mail", "질문사항", "출석", "수신동의 여부"),
)
ATTENDANCE = (
    dict.fromkeys(("참석", "출석", "O"), "attended")
    | dict.fromkeys(("불참", "결석", "X"), "absent")
    | {"": "unknown"}
)
CONSENT = dict.fromkeys(("동의", "Y", "예"), "opted_in") | dict.fromkeys(
    ("미동의", "N", "아니오"), "opted_out"
)
COMPANY_MARKER = re.compile(r"\(주\)|㈜|주식회사")


def workbook_rows(path, *header_options, sheet_name=None):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet_name is not None and sheet_name not in workbook.sheetnames:
            raise ValueError(f"{path.name}: {sheet_name} 시트를 찾을 수 없습니다.")
        rows = (workbook[sheet_name] if sheet_name else workbook.active).values
        headers = next(rows, ())
        columns = next(
            (option for option in header_options if set(option) <= set(headers)), None
        )
        if columns is None:
            raise ValueError(f"{path.name}: 지원되는 양식의 필수 열을 확인해 주세요.")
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


def load_roster(path):
    roster = {}
    for row_number, row in workbook_rows(path, *ROSTER_HEADERS):
        name, company, title, email, question, attendance, consent = map(cell_text, row)
        normalized_email = email.lower()
        location = f"{path.name} {row_number}행"
        if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError(f"{location}: 이름 또는 이메일이 유효하지 않습니다.")
        if normalized_email in roster:
            raise ValueError(f"{location}: 동일한 이메일이 명단에 여러 번 나옵니다.")
        if attendance not in ATTENDANCE or consent not in CONSENT:
            raise ValueError(f"{location}: 참석 또는 수신 동의 값이 유효하지 않습니다.")
        roster[normalized_email] = (
            {
                "name": name,
                "email": email,
                "normalized_email": normalized_email,
                "company_name_raw": company or None,
                "company_name_normalized": normalize_company(company) or None,
                "job_title": title or None,
            },
            {
                "attendance_status": ATTENDANCE[attendance],
                "pre_event_question": question or None,
            },
            {"consent_status": CONSENT[consent], "raw_value": consent},
        )
    if not roster:
        raise ValueError(f"{path.name}: 등록할 참가자가 없습니다.")
    return roster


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
        imported_ids = set()
        for email, (profile, participation, consent) in sorted(
            roster.items(), key=lambda item: item[0]
        ):
            participant_id = conn.execute(
                select(participant_email_aliases.c.participant_id).where(
                    participant_email_aliases.c.normalized_email == email
                )
            ).scalar_one_or_none()
            if participant_id is None:
                participant_id = upsert_profile(conn, profile)
            elif (
                conn.execute(
                    select(event_participations.c.participation_id).where(
                        event_participations.c.event_id == event_id,
                        event_participations.c.participant_id == participant_id,
                    )
                ).scalar_one_or_none()
                is not None
            ):
                continue
            if participant_id in imported_ids:
                raise ValueError(
                    f"{roster_file.name}: 병합된 참가자의 명단 행이 중복됩니다."
                )
            imported_ids.add(participant_id)
            identity = {"event_id": event_id, "participant_id": participant_id}
            for table, values in (
                (event_participations, participation),
                (consent_records, consent),
            ):
                conn.execute(
                    insert(table)
                    .values(
                        **identity,
                        **values,
                        **(
                            {"participation_id": uuid4()}
                            if table is event_participations
                            else {}
                        ),
                    )
                    .on_conflict_do_update(
                        index_elements=[table.c.event_id, table.c.participant_id],
                        set_=values,
                    )
                )
    return event


def upsert_profile(conn, profile):
    upsert = insert(participants).values(participant_id=uuid4(), **profile)
    changed = or_(
        *(
            participants.c[key].is_distinct_from(value)
            for key, value in profile.items()
            if key != "normalized_email"
        )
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
            where=changed,
        ).returning(participants.c.participant_id)
    ).scalar_one_or_none()
    if participant_id is None:
        participant_id = conn.execute(
            participants.select()
            .with_only_columns(participants.c.participant_id)
            .where(participants.c.normalized_email == profile["normalized_email"])
        ).scalar_one()
    return participant_id
