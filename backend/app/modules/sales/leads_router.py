"""영업 후보 · 맡기 API — C(한지원)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.orm import get_db
from app.modules.participants.b_view import VIEW, ParticipantView
from app.core.config import as_of
from app.modules.sales import leads, status_rules
from app.modules.sales.router import _h
from app.security.roles import Actor, get_actor, require

router = APIRouter(prefix="/api/sales", tags=["sales"])


@router.get("/candidates")
def list_candidates(event_id: Optional[str] = None, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                    _: Actor = Depends(get_actor)):
    """영업 후보 (아직 안 넘어간 고객, 순위 순). 세 역할 모두 조회 — 영업팀은 후보까지 본다 (권한정책 v0.9 5.4)."""
    return leads.candidates(db, src, event_id)


class TakeIn(BaseModel):
    participant_id: str
    event_id: str


class HandOverIn(BaseModel):
    participant_id: str
    event_id: str
    reason: str


@router.post("/handoffs/manual", status_code=201)
def hand_over(body: HandOverIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
              actor: Actor = Depends(require("ops", "head"))):
    """매니저 판단으로 넘기기 (요구사항 밖 추가). 이유 필수, 상태는 '영업팀 요청'."""
    try:
        return _h(leads.hand_over(db, src, body.participant_id, body.event_id, body.reason, actor.name, actor.role), detail=True)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(409 if "이미" in str(e) else 422, str(e))


@router.post("/candidates/take", status_code=201)
def take(body: TakeIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
         actor: Actor = Depends(require("sales"))):
    """영업팀이 후보를 '맡기' → 인계 목록에 들어간다."""
    try:
        return _h(leads.take(db, src, body.participant_id, body.event_id, actor.name), detail=True)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(409, str(e))


@router.get("/handoffs/{handoff_id}/status-history")
def status_history(handoff_id: int, db: Session = Depends(get_db), _: Actor = Depends(get_actor)):
    """FR-141 상태 변경 이력 (누가·언제·이전→새, 종료 이유·보류 날짜)."""
    return status_rules.history(db, handoff_id)


@router.get("/today")
def today(_: Actor = Depends(get_actor)):
    """화면의 '오늘' — 시연에서는 기준일(REAX_AS_OF). 결과 입력 '연락한 날'의 기본값으로 쓴다 (화면 점검 12-03).
    브라우저 날짜를 쓰면 시연 기준일과 어긋나 '다시 연락할 날'이 끝내 오지 않는다."""
    return {"as_of": as_of().isoformat()}


@router.get("/follow-ups")
def follow_ups(db: Session = Depends(get_db), _: Actor = Depends(get_actor)):
    """다시 연락할 날이 잡힌 건 — 오늘까지(due=True)와 예정(due=False) 모두 (FR-141 ④, 플로우 점검 12-03)."""
    on = as_of()
    return [{**_h(h), "follow_up_date": d.isoformat(), "due": d <= on} for h, d in status_rules.follow_ups(db)]


@router.get("/missing")
def missing(event_id: Optional[str] = None, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
            _: Actor = Depends(require("ops", "head"))):
    """FR-143 바로 인계 조건에 맞는데 아직 인계 목록에 없는 사람. 비어 있어야 정상 (자동 인계가 넣음)."""
    return leads.missing(db, src, event_id)


@router.get("/funnel")
def funnel(db: Session = Depends(get_db), _: Actor = Depends(get_actor)):
    """대시보드 '영업 리드' 퍼널 — 넘긴 건 → 대응한 건 → 후속 처리를 입력한 건. 세 역할 모두 조회 (숫자만)."""
    return leads.funnel(db)
