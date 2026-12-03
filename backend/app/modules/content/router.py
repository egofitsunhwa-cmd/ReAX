"""발행 글 · 관심사 API."""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.orm import get_db
from app.modules.content import service
from app.modules.content.models import Article, InterestEdit
from app.modules.participants.b_view import VIEW, ParticipantView
from app.security.roles import Actor, get_actor, require

router = APIRouter(prefix="/api", tags=["content"])


def _art(a: Article) -> dict:
    return {"article_id": a.article_id, "published_at": a.published_at.isoformat(), "channel": a.channel,
            "title": a.title, "topic": a.topic, "audience": a.audience, "url": a.url, "status": a.status,
            "status_reason": a.status_reason}


class ArticleIn(BaseModel):
    title: str
    topic: str
    audience: str
    channel: str
    url: str
    published_at: date


@router.get("/content/articles")
def search(q: Optional[str] = None, topic: Optional[str] = None, audience: Optional[str] = None,
           channel: Optional[str] = None, date_from: Optional[date] = None, date_to: Optional[date] = None,
           include_needs_check: bool = False, db: Session = Depends(get_db), _: Actor = Depends(get_actor)):
    """FR-044 발행 글 검색 · FR-056 발행 기간별 조회."""
    return [_art(a) for a in service.search_articles(db, q=q, topic=topic, audience=audience, channel=channel,
                                                      date_from=date_from, date_to=date_to,
                                                      include_needs_check=include_needs_check)]


@router.post("/content/articles", status_code=201)
def create(body: ArticleIn, db: Session = Depends(get_db), _: Actor = Depends(require("head", "ops"))):
    """FR-045·056 신규 글 등록."""
    return _art(service.create_article(db, **body.model_dump()))


@router.get("/content/articles/{article_id}")
def get_article(article_id: str, db: Session = Depends(get_db), _: Actor = Depends(get_actor)):
    a = db.get(Article, article_id)
    if not a:
        raise HTTPException(404, "글이 없습니다")
    return _art(a)


# ---------------------------------------------------------------- 관심사
def _rec(r) -> dict:
    return {"participant_id": r.participant_id, "event_id": r.event_id, "primary_topic": r.primary_topic,
            "tags": r.tags, "adoption": r.adoption, "recommendation": r.recommendation, "engine": r.engine,
            "needs_review": r.needs_review, "review_reasons": r.review_reasons,
            "new_topic_suggestion": r.new_topic_suggestion, "edited_by": r.edited_by}


@router.get("/ai/status")
def ai_status(db: Session = Depends(get_db), _: Actor = Depends(require("head", "ops"))):
    """AI 분석이 켜져 있는지 (꺼져 있으면 규칙만으로 판단한다)."""
    return service.ai_status(db)


@router.post("/interests/run")
def run(event_id: Optional[str] = None, send_date: Optional[date] = None, db: Session = Depends(get_db),
        src: ParticipantView = Depends(VIEW), _: Actor = Depends(require("head", "ops"))):
    """FR-036~041 관심사 분석 실행 (행사 하나 또는 전체)."""
    return service.run_interests(db, src, event_id, send_date)


@router.get("/interests")
def list_(event_id: Optional[str] = None, topic: Optional[str] = None, needs_review: Optional[bool] = None,
          db: Session = Depends(get_db), _: Actor = Depends(require("head", "ops"))):
    return [_rec(r) for r in service.list_interests(db, event_id=event_id, topic=topic, needs_review=needs_review)]


@router.get("/interests/unmet")
def unmet(db: Session = Depends(get_db), _: Actor = Depends(require("head", "ops"))):
    """FR-051 미충족 관심사."""
    return service.unmet_interests(db)


@router.get("/interests/{participant_id}/{event_id}")
def get_one(participant_id: str, event_id: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    """FR-042 근거 포함 조회. 영업팀장은 인계 대상만 (FR-175·191)."""
    if actor.role == "sales":
        from app.modules.sales.models import SalesHandoff
        if not db.scalar(select(SalesHandoff).where(SalesHandoff.participant_id == participant_id)):
            raise HTTPException(403, "영업팀장은 영업 인계 대상만 조회할 수 있습니다")
    r = service.get_interest(db, participant_id, event_id)
    if not r:
        raise HTTPException(404, "관심사 결과가 없습니다")
    out = _rec(r)
    out["edits"] = [{"before": e.before_topic, "after": e.after_topic, "note": e.note, "editor": e.editor,
                     "edited_at": e.edited_at.isoformat()}
                    for e in db.scalars(select(InterestEdit).where(InterestEdit.record_id == r.id))]
    return out


class InterestEditIn(BaseModel):
    primary_topic: str
    note: Optional[str] = None


@router.patch("/interests/{participant_id}/{event_id}")
def edit(participant_id: str, event_id: str, body: InterestEditIn, db: Session = Depends(get_db),
         src: ParticipantView = Depends(VIEW), actor: Actor = Depends(require("head", "ops"))):
    """FR-043 관심사 수정 (수정 이력 기록, 추천 글 다시 계산)."""
    r = service.get_interest(db, participant_id, event_id)
    if not r:
        raise HTTPException(404, "관심사 결과가 없습니다")
    try:
        return _rec(service.edit_interest(db, r, body.primary_topic, actor.name, body.note, src))
    except ValueError as e:
        raise HTTPException(422, str(e))


# ---------------------------------------------------------------- 참가자 누적 관심사 프로필 (설계서 §5.6)
@router.post("/interest-profiles/run")
def run_profiles(participant_id: Optional[str] = None, send_date: Optional[date] = None,
                 event_id: Optional[str] = None, force: bool = False, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                 _: Actor = Depends(require("head", "ops"))):
    """참가자별 전체 이력(사전 질문·설문·참석)으로 누적 관심사 프로필 생성·저장.
    입력이 달라진 사람(새 신청자 포함)만 분석한다 (force=true 면 전체). event_id 로 특정 행사 신청자만. LLM 실패 시 이전 결과 유지."""
    return service.run_profiles(db, src, participant_id, send_date, event_id, force)


@router.get("/interest-profiles")
def list_profiles(needs_review: Optional[bool] = None, interest_id: Optional[str] = None,
                  db: Session = Depends(get_db), _: Actor = Depends(require("head", "ops"))):
    return [{"participant_id": r.participant_id, "primary_interest_id": r.primary_interest_id,
             "requires_review": r.requires_review, "llm_failed": r.llm_failed, "updated_at": r.updated_at.isoformat()}
            for r in service.list_profiles(db, needs_review=needs_review, interest_id=interest_id)]


@router.get("/interest-profiles/pending")
def pending_profiles(db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                     _: Actor = Depends(require("head", "ops"))):
    """분석이 필요한데 아직 안 된 참가자 (no_profile / stale / llm_failed). 자동 분석이 실패해도 여기에 남는다."""
    return service.pending_profiles(db, src)


@router.post("/interest-profiles/{participant_id}/ensure")
def ensure_profile(participant_id: str, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                   _: Actor = Depends(require("head", "ops"))):
    """참가자 상세를 열 때: 분석이 없거나 새 행사·설문으로 낡은 경우에만 그 사람을 분석한다 (이미 최신이면 아무것도 안 함)."""
    return service.analyze_needed(db, src, only={participant_id})


@router.get("/interest-profiles/{participant_id}")
def get_profile(participant_id: str, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)):
    """근거 기록 ID·원문 인용·집계 수치 포함. 영업팀장은 인계 대상만 (FR-175·191)."""
    if actor.role == "sales":
        from app.modules.sales.models import SalesHandoff
        if not db.scalar(select(SalesHandoff).where(SalesHandoff.participant_id == participant_id)):
            raise HTTPException(403, "영업팀장은 영업 인계 대상만 조회할 수 있습니다")
    r = service.get_profile(db, participant_id)
    if not r:
        raise HTTPException(404, "누적 관심사 프로필이 없습니다 (POST /api/interest-profiles/run 먼저)")
    return r.profile
