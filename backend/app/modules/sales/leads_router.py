"""영업 후보 · 맡기 API — C(한지원)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.orm import get_db
from app.modules.participants.b_view import VIEW, ParticipantView
from app.modules.sales import leads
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
        return _h(leads.hand_over(db, src, body.participant_id, body.event_id, body.reason, actor.name), detail=True)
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
