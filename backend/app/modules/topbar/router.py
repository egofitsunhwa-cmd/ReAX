"""상단바 API: 전체 검색, 알림."""
from __future__ import annotations

import app.core.config  # noqa: F401

from app.db.orm import get_db
from app.modules.participants.b_view import VIEW, ParticipantView
from app.modules.topbar import service
from app.security.roles import Actor, get_actor
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api", tags=["topbar"])


@router.get("/search")
def search(q: str = Query("", max_length=100), db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
           actor: Actor = Depends(get_actor)):
    """참가자·행사·메일 전체 검색 (2글자 이상). 영업팀장은 넘겨받은 참가자만."""
    return service.search(db, src, q, actor.role)


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW), actor: Actor = Depends(get_actor)):
    """역할별로 지금 처리해야 하는 일의 건수."""
    return service.notifications(db, src, actor.role)
