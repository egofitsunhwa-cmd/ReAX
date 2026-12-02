"""문의 실적 집계 — C(한지원) FR-145~147 (2026-12-02 결정).

- FR-145 견적 요청·미팅 확정만 문의로 센다. 고객(참가자)당 1건 (sales_inquiries, 상태 규칙이 자동 기록).
- FR-146 소개서 요청·일반 질문은 세지 않는다 (sales_inquiries 에 들어오지 않음).
- FR-147 문의일 이전(당일 포함)에 실제로 참석한 행사 중 가장 최근 행사의 성과로 센다.
  신청만 하고 불참한 행사와 문의일 이후 행사는 후보에서 뺀다. 해당 행사가 없으면 '귀속 행사 없음'.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.participants.b_view import ParticipantView
from app.modules.sales.c_models import SalesInquiry


def attribute(attended: list[tuple[str, date]], inquiry_date: date) -> Optional[str]:
    """attended = [(event_id, 행사일)] 실제 참석한 행사만. 문의일 이전·당일 중 가장 최근 행사."""
    before = [(d, e) for e, d in attended if d <= inquiry_date]
    return max(before)[1] if before else None


def summary(db: Session, src: ParticipantView, *, with_names: bool) -> dict:
    items, by_event = [], defaultdict(lambda: {"inquiries": 0, "companies": set()})
    for q in db.scalars(select(SalesInquiry).order_by(SalesInquiry.inquiry_date, SalesInquiry.id)):
        rows = [r for r in src.rows if r.participant_id == str(q.participant_id)]
        attended = [(r.event_id, r.event_date) for r in rows if r.attended is True]
        ev = attribute(attended, q.inquiry_date)
        company = rows[-1].company if rows else ""
        b = by_event[ev]
        b["inquiries"] += 1
        if company:
            b["companies"].add(company)
        item = {"inquiry_type": q.inquiry_type, "inquiry_date": q.inquiry_date.isoformat(), "event_id": ev}
        if with_names:
            item.update(participant_id=str(q.participant_id), name=rows[-1].name if rows else None, company=company)
        items.append(item)
    events = []
    for ev, b in by_event.items():
        info = src.events.get(ev) if ev else None
        events.append({"event_id": ev, "event_name": info.name if info else "귀속 행사 없음",
                       "event_date": info.event_date.isoformat() if info else None,
                       "inquiries": b["inquiries"], "companies": len(b["companies"])})
    events.sort(key=lambda x: (x["event_date"] or "9999", x["event_id"] or ""))
    all_companies = set().union(*(b["companies"] for b in by_event.values())) if by_event else set()
    return {"total": len(items), "companies": len(all_companies), "by_event": events, "items": items}
