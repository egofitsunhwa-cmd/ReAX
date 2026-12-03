import hashlib
import json
from collections import Counter
from datetime import date, datetime
from uuid import uuid4
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from app.db.schema import events, historical_contacts
from app.ingestion.event_roster import cell_text, normalize_company, workbook_rows
from app.ingestion.report import ImportReport
from app.modules.interactions.records import contact_candidates
from app.modules.participants.merges import lock_participants
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

CONTACT_HEADERS = ("행사 ID", "이름", "회사", "연락일", "방법", "메모", "결과")


def preview_contacts(engine, source, *, source_name):
    report = ImportReport(columns=CONTACT_HEADERS)
    counts = import_contacts(engine, source, source_name=source_name, report=report, dry_run=True)
    result = report.summary(succeeded=counts["inserted"], unchanged=counts["duplicates"])
    result["link_review_count"] = counts["review_required"]
    return result


def import_contacts(engine, source, *, source_name=None, report=None, dry_run=False):
    name = source_name or source.name
    try:
        rows = workbook_rows(source, CONTACT_HEADERS, source_name=name)
        return _import_contacts(engine, rows, name, report, dry_run)
    except (BadZipFile, InvalidFileException, KeyError, OSError, ParseError) as exc:
        raise ValueError(f"{name}: 엑셀 통합 문서를 읽을 수 없습니다.") from exc


def _import_contacts(engine, rows, source_name, report, dry_run):
    counts = {"inserted": 0, "linked": 0, "review_required": 0, "duplicates": 0}
    occurrences = Counter()
    with engine.begin() as conn:
        lock_participants(conn)
        event_ids = set(conn.scalars(select(events.c.event_id)))
        for row_number, row in rows:
            event_id, name, company, raw_date, method, message, outcome = map(cell_text, row)
            invalid_fields = [
                field for field, value in zip(CONTACT_HEADERS, (event_id, name, company, raw_date, method, message, outcome), strict=True)
                if not value
            ]
            error = ""
            field = ""
            value = ""
            if event_id not in event_ids:
                field, value, error = "행사 ID", event_id, "등록된 행사를 확인해 주세요."
            elif invalid_fields:
                field, error = ", ".join(invalid_fields), "연락 기록의 필수값을 확인해 주세요."
            else:
                try:
                    contact_date = row[3].date() if isinstance(row[3], datetime) else date.fromisoformat(raw_date)
                except ValueError:
                    field, value, error = "연락일", raw_date, "연락일 형식이 잘못되었습니다."
            if error:
                detail = f"{source_name} {row_number}행: {error}"
                if report is None:
                    raise ValueError(detail)
                report.add_issue(row_number, "invalid", field, value, detail)
                continue
            normalized_company = normalize_company(company)
            key_payload = [
                event_id,
                name,
                company,
                contact_date.isoformat(),
                method,
                message,
                outcome,
            ]
            if report is not None and company != normalized_company:
                report.add_mapping("회사", company, normalized_company, "회사명 정규화")
            digest = hashlib.sha256(
                json.dumps(key_payload, ensure_ascii=False).encode()
            ).hexdigest()
            occurrences[digest] += 1
            candidates = contact_candidates(conn, event_id, name, normalized_company)
            participant_id = (
                candidates[0]["participant_id"] if len(candidates) == 1 else None
            )
            inserted = conn.scalar(
                insert(historical_contacts)
                .values(
                    contact_id=uuid4(),
                    event_id=event_id,
                    participant_id=participant_id,
                    source_key=f"{digest}:{occurrences[digest]}",
                    source_name=name,
                    source_company=company,
                    normalized_company=normalized_company,
                    contact_date=contact_date,
                    method=method,
                    message=message,
                    outcome=outcome,
                )
                .on_conflict_do_nothing(
                    index_elements=[historical_contacts.c.source_key]
                )
                .returning(historical_contacts.c.contact_id)
            )
            if inserted is None:
                counts["duplicates"] += 1
            else:
                counts["inserted"] += 1
                counts[
                    "linked" if participant_id is not None else "review_required"
                ] += 1
        if dry_run:
            conn.rollback()
    return counts
