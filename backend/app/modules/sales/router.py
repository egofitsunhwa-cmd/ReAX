"""영업 인계 목록 · 결과 입력 API."""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.core.config import as_of
from app.db.orm import get_db
from app.modules.participants.b_view import VIEW, ParticipantView
from app.modules.sales import service, status_rules
from app.modules.sales.models import SalesHandoff, SalesResult
from app.security.roles import Actor, get_actor, require

router = APIRouter(prefix="/api/sales", tags=["sales"])


def _h(h: SalesHandoff, detail: bool = False) -> dict:
    p = h.packet or {}
    priority, lead_types, basis = status_rules.shown_lead(object_session(h), h)  # C: 옛 high/medium 은 확정 규칙으로 다시 판정해 보임 (김선화 확인 필요)
    out = {"id": h.id, "participant_id": h.participant_id, "event_id": h.event_id, "lead_types": lead_types,
           "priority": priority, "due_date": h.due_date.isoformat() if h.due_date else None, "status": h.status,
           "overdue": bool(h.due_date and h.due_date < as_of() and h.status == "인계 대기"),
           "overdue_days": (as_of() - h.due_date).days if h.due_date and h.due_date < as_of() and h.status == "인계 대기" else 0,  # C: 며칠 늦었는지 (김선화 확인 필요)
           "name": p.get("참가자", {}).get("이름"), "company": p.get("참가자", {}).get("회사"),
           "job_title": p.get("참가자", {}).get("직함"), "event_name": p.get("행사", {}).get("행사명"),
           "question": p.get("질문"), "interest": (p.get("관심사") or {}).get("대표"),
           "basis": status_rules.shown_basis(object_session(h), basis),  # C: 요구사항 번호 빼고 아이디→이름 (김선화 확인 필요)
           "rules_version": h.rules_version,
           "result_new": status_rules.result_new(object_session(h), h.id),  # C: 최근 7일 안 결과 입력 — '영업 결과 도착' (김선화 확인 필요)
           "next_contact": status_rules.next_contact(object_session(h), h),  # C: 다시 연락할 날 — 기한 칸에 (김선화 확인 필요)
           "status_changed_at": status_rules.last_changed(object_session(h), h.id)}  # C: 마지막으로 바꾼 날 (FR-144)
    if detail:
        out["packet"] = {**p, "인계 근거": out["basis"]} if "인계 근거" in p else p  # C: 상세 창도 같은 글 (김선화 확인 필요)
        out["status_note"] = h.status_note
    return out


@router.post("/handoffs/build")
def build(event_id: Optional[str] = None, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
          _: Actor = Depends(require("head", "ops"))):
    """인계 후보 생성 (임시 규칙, C 규칙 확정 전)."""
    return dict(service.build_handoffs(db, src, event_id))


@router.get("/handoffs")
def list_(status: Optional[str] = None, priority: Optional[str] = None, event_id: Optional[str] = None,
          overdue: bool = False, db: Session = Depends(get_db), _: Actor = Depends(get_actor)):
    """FR-139 영업 인계 목록 (세 역할 모두 조회 가능, 우선순위·기한 순)."""
    rows = service.list_handoffs(db, status=status, priority=priority, event_id=event_id,
                                 overdue_on=as_of() if overdue else None)
    return [_h(h) for h in status_rules.sort_shown(db, rows)]  # C: 다시 판정한 순위로 줄 세움 (김선화 확인 필요)


def _get(db: Session, handoff_id: int) -> SalesHandoff:
    h = db.get(SalesHandoff, handoff_id)
    if not h:
        raise HTTPException(404, "인계 건이 없습니다")
    return h


@router.get("/handoffs/{handoff_id}")
def detail(handoff_id: int, db: Session = Depends(get_db), _: Actor = Depends(get_actor)):
    """FR-212 영업 전달 양식 (행사·질문·누가 어떤 답·설문·관심사·추천 글·과거 연락)."""
    return _h(_get(db, handoff_id), detail=True)


class ResultIn(BaseModel):
    outcome: str
    contacted_at: date
    method: str = "전화"
    memo: Optional[str] = None
    promise_text: Optional[str] = None
    promise_owner: Optional[str] = None
    promise_due: Optional[date] = None
    status_after: Optional[str] = None
    follow_up_date: Optional[date] = None      # C: 보류일 때 다시 연락할 날 (FR-141)


@router.post("/handoffs/{handoff_id}/results", status_code=201)
def add_result(handoff_id: int, body: ResultIn, db: Session = Depends(get_db), actor: Actor = Depends(require("sales"))):
    """FR-140 영업 연락 결과 입력 (영업팀장 전용, FR-176) · FR-141 상태 · FR-142 후속 약속."""
    try:
        r = service.add_result(db, _get(db, handoff_id), recorded_by=actor.name, **body.model_dump())
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"id": r.id, "status_after": r.status_after}


@router.get("/handoffs/{handoff_id}/results")
def results(handoff_id: int, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    """FR-144 영업 연락 이력. 매니저·본부장에게는 결과의 자세한 내용(메모·약속·방법)을 빼고 준다 (C, 권한정책 v0.9 5.3)."""
    _get(db, handoff_id)
    rows = [{"id": r.id, "outcome": r.outcome, "status_after": r.status_after, "contacted_at": r.contacted_at.isoformat(),
             "method": r.method, "memo": r.memo, "promise_text": r.promise_text, "promise_owner": r.promise_owner,
             "promise_due": r.promise_due.isoformat() if r.promise_due else None,
             "recorded_by": status_rules.who(db, r.recorded_by),  # C: 아이디 대신 이름 (김선화 확인 필요)
             "recorded_at": r.recorded_at.isoformat()}
            for r in db.scalars(select(SalesResult).where(SalesResult.handoff_id == handoff_id).order_by(SalesResult.id))]
    return rows if actor.role == "sales" else [status_rules.event_team_view(r) for r in rows]


class StatusIn(BaseModel):
    status: str
    note: Optional[str] = None
    follow_up_date: Optional[date] = None      # C: 보류일 때 다시 연락할 날 (FR-141)


@router.patch("/handoffs/{handoff_id}/status")
def set_status(handoff_id: int, body: StatusIn, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    """FR-141 상태 변경 · FR-214 운영 매니저의 '영업팀 요청'."""
    try:
        return _h(service.set_status(db, _get(db, handoff_id), body.status, body.note, actor.role,
                                     actor=actor.name, follow_up_date=body.follow_up_date), detail=True)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
