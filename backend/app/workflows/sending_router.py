"""발송 일정 API (C 파트, 화면 H-09 · FR-121·122·123·125)."""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.orm import get_db
from app.modules.participants.b_view import VIEW, ParticipantView
from app.security.roles import Actor, require
from app.workflows import sending

router = APIRouter(prefix="/api/sending", tags=["sending"])
staff = require(*sending.SEND_ROLES)


@router.get("/schedule")
def schedule_week(start: Optional[date] = None, days: int = 7, db: Session = Depends(get_db),
                  src: ParticipantView = Depends(VIEW), _: Actor = Depends(staff)):
    """FR-121 발송 일정 (기본: 기준일이 있는 주 월요일부터 7일). 날짜 → 메일 종류·행사/회차 묶음 → 예정 시각·상태별 수·칩."""
    return sending.calendar(db, src, start, days)


@router.get("/items")
def mail_items(day: Optional[date] = None, kind: Optional[str] = None, event_id: Optional[str] = None,
               issue_date: Optional[date] = None, state: Optional[str] = None, db: Session = Depends(get_db),
               src: ParticipantView = Depends(VIEW), _: Actor = Depends(staff)):
    """FR-123 메일별 발송 상태와 칩 (D-1 · 오늘 · 승인 지연 · 발송 지연 · 기한 지남 · 발송 막힘)."""
    return sending.items(db, src, day=day, kind=kind, event_id=event_id, issue_date=issue_date, state_filter=state)


class SimulateIn(BaseModel):
    draft_ids: Optional[list[int]] = Field(default=None, max_length=2000)


@router.post("/simulate")
def simulate(body: SimulateIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
             actor: Actor = Depends(staff)):
    """FR-122 시뮬레이션 실행: 예정 시각이 된 승인 메일만 가상 발송 (본부장·운영 매니저). 막힌 메일은 이유와 함께 남는다."""
    try:
        return sending.simulate(db, src, actor.name, actor.role, body.draft_ids)
    except PermissionError as e:
        raise HTTPException(403, str(e))


@router.get("/alerts")
def alerts(db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW), _: Actor = Depends(staff)):
    """FR-125 승인 지연 알림 메일 목록과 처리 결과."""
    return sending.list_alerts(db, src)


@router.post("/alerts/run")
def run_alerts(db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW), _: Actor = Depends(staff)):
    """FR-125 지금 알림 점검 (서버는 주기적으로도 점검한다)."""
    return sending.run_alerts(db, src)
