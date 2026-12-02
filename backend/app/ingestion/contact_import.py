import hashlib
import json
from collections import Counter
from datetime import date, datetime
from uuid import uuid4

from app.db.schema import events, historical_contacts
from app.ingestion.event_roster import cell_text, normalize_company, workbook_rows
from app.modules.interactions.records import contact_candidates
from app.modules.participants.merges import lock_participants
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

CONTACT_HEADERS = ("행사 ID", "이름", "회사", "연락일", "방법", "메모", "결과")


def import_contacts(engine, path):
    counts = {"inserted": 0, "linked": 0, "review_required": 0, "duplicates": 0}
    occurrences = Counter()
    with engine.begin() as conn:
        lock_participants(conn)
        event_ids = set(conn.scalars(select(events.c.event_id)))
        for row_number, row in workbook_rows(path, CONTACT_HEADERS):
            event_id, name, company, raw_date, method, message, outcome = map(
                cell_text, row
            )
            if event_id not in event_ids or not all(
                (name, company, method, message, outcome)
            ):
                raise ValueError(
                    f"{path.name} {row_number}행: 등록된 행사와 연락 기록의 필수값을 확인해 주세요."
                )
            try:
                contact_date = (
                    row[3].date()
                    if isinstance(row[3], datetime)
                    else date.fromisoformat(raw_date)
                )
            except ValueError as exc:
                raise ValueError(
                    f"{path.name} {row_number}행: 연락일 형식이 잘못되었습니다."
                ) from exc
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
    return counts
