"""문의 실적 API — C(한지원) FR-145~147."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.orm import get_db
from app.modules.participants.b_view import VIEW, ParticipantView
from app.modules.reporting import inquiries
from app.security.roles import Actor, get_actor

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/inquiries")
def inquiry_summary(db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW), actor: Actor = Depends(get_actor)):
    """문의 실적: 전체 건수·회사 수·행사별 귀속 (FR-145~147).
    영업팀에는 이름 없는 숫자만 (권한정책 v0.9 5.4 '전체 현황'), 매니저·본부장에는 사람별 목록도 준다."""
    return inquiries.summary(db, src, with_names=actor.role in ("ops", "head"))
