"""과거 감사 메일 발송 기록: 원본 행사 목록(00_행사목록*.xlsx)의 '감사 메일 발송일'을 읽어 둔다."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Optional

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.db.schema import events
from app.modules.communications.models import EventMailHistory

COLUMNS = ("행사 ID", "감사 메일 발송일", "비고")


def _as_date(value) -> Optional[date]:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None                                   # '발송하지 못함' 등 날짜가 아닌 값 = 보내지 못함


def load_history(db: Session, workbook: Path) -> dict:
    """행사 목록 파일에서 발송 기록을 읽어 저장한다 (다시 실행해도 같은 결과). 등록된 행사만 반영한다."""
    wb = load_workbook(workbook, read_only=True, data_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    wb.close()
    header = [str(c).strip() if c else "" for c in rows[0]]
    if any(c not in header for c in COLUMNS[:2]):
        raise ValueError(f"행사 목록에 '{COLUMNS[0]}'·'{COLUMNS[1]}' 칸이 필요합니다")
    known = set(db.scalars(select(events.c.event_id)))
    out = {"sent": 0, "not_sent": 0}
    for r in rows[1:]:
        rec = dict(zip(header, r))
        ev = str(rec.get("행사 ID") or "").strip()
        if ev not in known:
            continue
        raw, sent_on = rec.get("감사 메일 발송일"), _as_date(rec.get("감사 메일 발송일"))
        note = " · ".join(str(x).strip() for x in (None if sent_on else raw, rec.get("비고")) if x) or None
        row = db.get(EventMailHistory, ev) or EventMailHistory(event_id=ev)
        row.thank_you_sent_on, row.note, row.source = sent_on, note, workbook.name
        db.add(row)
        out["sent" if sent_on else "not_sent"] += 1
    db.commit()
    return out


def past_sent_on(db: Session, event_id: str) -> Optional[date]:
    """시연 기준일까지 이미 감사 메일을 보낸 행사면 그 발송일."""
    row = db.get(EventMailHistory, event_id)
    return row.thank_you_sent_on if row and row.thank_you_sent_on and row.thank_you_sent_on <= as_of() else None


PAST_REASON = "과거에 이미 보낸 행사"


def past_reason(sent_on: date) -> str:
    return f"{PAST_REASON}: {sent_on.isoformat()}에 감사 메일을 발송한 기록이 있어 다시 보내지 않음"
