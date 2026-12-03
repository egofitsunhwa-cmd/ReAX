import re

from app.db.schema import roster_contact_checks
from app.ingestion.event_roster import save_roster
from app.ingestion.survey_import import resolve_participant
from app.modules.participants.merges import lock_participants
from sqlalchemy import func, select


def open_checks(conn):
    checks = roster_contact_checks.c
    rows = conn.execute(select(roster_contact_checks).where(checks.resolved_at.is_(None)).order_by(
        checks.event_id, checks.profile["name"].astext, checks.check_id
    )).mappings()
    return [
        {
            "check_id": row["check_id"], "event_id": row["event_id"],
            "name": row["profile"]["name"], "company": row["profile"]["company_name_normalized"],
            "job_title": row["profile"]["job_title"],
            "attendance_status": row["participation"]["attendance_status"],
            "consent_status": row["consent"]["consent_status"],
        }
        for row in rows
    ]


def resolve_check(conn, check_id, email):
    normalized = email.lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
        raise ValueError("유효한 이메일 주소를 입력해 주세요.")
    lock_participants(conn)
    checks = roster_contact_checks.c
    row = conn.execute(select(roster_contact_checks).where(
        checks.check_id == check_id, checks.resolved_at.is_(None)
    ).with_for_update()).mappings().one_or_none()
    if row is None:
        return False
    existing, _ = resolve_participant(conn, row["event_id"], normalized)
    if existing is not None:
        raise ValueError("해당 행사 명단에 이미 등록된 이메일입니다.")
    profile = {**row["profile"], "email": email, "normalized_email": normalized}
    roster = {normalized: (1, profile, row["participation"], row["consent"])}
    save_roster(conn, row["event_id"], roster, "연락처 확인")
    conn.execute(roster_contact_checks.update().where(checks.check_id == check_id).values(resolved_at=func.now()))
    return True
