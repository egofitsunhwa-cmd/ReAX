"""발행 글 등록·검색, 관심사 분석 실행·조회·수정, 미충족 관심사."""
from __future__ import annotations

import app.core.config  # noqa: F401  (저장소 최상위를 sys.path 에 추가해 ai 패키지를 불러옴)

from collections import Counter, defaultdict
from datetime import date
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai.agents.interest_agent import InterestAgent
from ai.clients.llm import LLMClient
from ai.validators.interest_validator import HUMAN_ANSWER_PREFIX
from ai.context.loader import load_articles
from ai.context.reference import load_reference, normalize_text
from ai.schemas.interest import Article as AIArticle, UNCLASSIFIED
from app.core.config import DATA_DIR, EVENT_META_PATH, as_of
import logging
import os

import hashlib
import json
from pathlib import Path

from ai.agents.profile_builder import apply_manual_edit, build_profile, input_fingerprint
from ai.schemas.profile import InterestProfile
from app.modules.content.models import (Article, InterestEdit, InterestProfileRecord, InterestRecord,
                                        LLMAnalysisCache)

log = logging.getLogger(__name__)
from app.modules.participants.b_view import ParticipantView


# ---------------------------------------------------------------- 발행 글
def _date_check(published_at: date) -> tuple[str, Optional[str]]:
    if published_at > as_of():
        return "needs_check", f"발행일 {published_at}이 기준일 {as_of()}보다 미래 — 확인 전 추천 제외 (FR-194)"
    return "active", None


def seed_articles(db: Session) -> int:
    n = 0
    for a in load_articles(DATA_DIR):
        if db.get(Article, a.article_id):
            continue
        status, reason = _date_check(a.published_at)
        db.add(Article(article_id=a.article_id, published_at=a.published_at, channel=a.channel, title=a.title,
                       topic=a.topic, audience=a.audience, url=a.url, status=status, status_reason=reason))
        n += 1
    db.commit()
    return n


def create_article(db: Session, *, title: str, topic: str, audience: str, channel: str, url: str,
                   published_at: date) -> Article:
    """FR-056 신규 글 등록. 주제가 분류 체계에 없으면 등록은 하되 확인 대상으로 둔다."""
    ids = [int(a[1:]) for a in db.scalars(select(Article.article_id)) if a[1:].isdigit()]
    status, reason = _date_check(published_at)
    if topic not in load_reference().topic_names and topic not in load_reference().non_interest_topics:
        status, reason = "needs_check", f"분류 체계에 없는 주제 '{topic}' — interest_taxonomy.json 추가 여부 확인"
    art = Article(article_id=f"A{(max(ids) if ids else 0) + 1:02d}", published_at=published_at, channel=channel,
                  title=title.strip(), topic=topic, audience=audience, url=url, status=status, status_reason=reason)
    db.add(art)
    db.commit()
    return art


def search_articles(db: Session, *, q: Optional[str] = None, topic: Optional[str] = None,
                    audience: Optional[str] = None, channel: Optional[str] = None,
                    date_from: Optional[date] = None, date_to: Optional[date] = None,
                    include_needs_check: bool = False) -> list[Article]:
    """FR-044 검색 / FR-056 발행 기간별 조회."""
    stmt = select(Article).order_by(Article.published_at.desc())
    if topic:
        stmt = stmt.where(Article.topic == topic)
    if audience:
        stmt = stmt.where(Article.audience == audience)
    if channel:
        stmt = stmt.where(Article.channel == channel)
    if date_from:
        stmt = stmt.where(Article.published_at >= date_from)
    if date_to:
        stmt = stmt.where(Article.published_at <= date_to)
    if not include_needs_check:
        stmt = stmt.where(Article.status == "active")
    rows = list(db.scalars(stmt))
    if q:
        nq = normalize_text(q)
        rows = [a for a in rows if nq in normalize_text(a.title) or nq in normalize_text(a.topic)]
    return rows


def active_ai_articles(db: Session) -> list[AIArticle]:
    return [AIArticle(article_id=a.article_id, published_at=a.published_at, channel=a.channel, title=a.title,
                      topic=a.topic, audience=a.audience, url=a.url)
            for a in db.scalars(select(Article).where(Article.status == "active"))]


# ---------------------------------------------------------------- 관심사
class DbLLMCache:
    """InterestAgent 의 llm_cache 로 쓰는 DB 저장소 (dict 처럼 동작)."""
    def __init__(self, db: Session):
        self.db = db

    def __contains__(self, key: str) -> bool:
        return self.db.get(LLMAnalysisCache, key) is not None

    def __getitem__(self, key: str) -> dict:
        return self.db.get(LLMAnalysisCache, key).result

    def __setitem__(self, key: str, value: dict) -> None:
        self.db.merge(LLMAnalysisCache(key=key, result=value))


LLM_CACHE_PATH = EVENT_META_PATH.with_name("llm_cache.json")


def load_llm_cache(db: Session, path: Optional[Path] = None) -> int:
    """저장소에 함께 둔 AI 답(data/fixtures/llm_cache.json)을 DB 캐시에 넣는다. API 키가 없는 PC 에서도 같은 분석 결과가 나온다.
    이미 있는 답은 덮어쓰지 않는다. 커밋은 호출한 쪽에서 한다. REAX_LLM_REPLAY=0 이면 하지 않는다. 새로 넣은 개수를 돌려준다."""
    path = path or LLM_CACHE_PATH
    if os.getenv("REAX_LLM_REPLAY", "1") == "0" or not path.exists():
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    have = set(db.scalars(select(LLMAnalysisCache.key)))
    new = {k: v for k, v in data["entries"].items() if k not in have}
    for key, result in new.items():
        db.add(LLMAnalysisCache(key=key, result=result, model=data.get("model", "")))
    db.flush()
    return len(new)


def build_agent(db: Session, send_date: Optional[date] = None) -> InterestAgent:
    """답변 모음에서 승인된 질문을 확인 캐시로 넣어 에이전트를 만든다 (FR-195)."""
    from app.modules.communications.models import AnswerEntry
    ref = load_reference()
    ref.known_path = None                       # 파일이 아니라 DB(답변 모음)가 원본
    ref.known_questions = {}
    approved: set[str] = set()
    for a in db.scalars(select(AnswerEntry).where(AnswerEntry.status == "approved")):
        approved.add(a.question_norm)
        if a.topic:                          # 주제까지 정해진 답변은 확인 캐시로도 쓴다 (분류·추천 글 재사용)
            ref.known_questions[a.question_norm] = {"topic": a.topic, "article_id": a.article_id,
                                                    "answer_status": "글로 안내 가능"}
    return InterestAgent(ref, active_ai_articles(db), send_date or as_of(), llm=LLMClient(), llm_cache=DbLLMCache(db),
                         approved_questions=approved)


def run_interests(db: Session, src: ParticipantView, event_id: Optional[str] = None,
                  send_date: Optional[date] = None, participant_ids: Optional[set] = None) -> dict:
    agent = build_agent(db, send_date)
    stats = Counter()
    for ctx in src.for_event(event_id):
        if participant_ids is not None and ctx.participant_id not in participant_ids:
            continue
        r = agent.run(ctx)
        rec = db.scalar(select(InterestRecord).where(InterestRecord.participant_id == ctx.participant_id,
                                                     InterestRecord.event_id == ctx.event_id))
        if rec and rec.edited_by:               # 담당자가 고친 관심사는 유지, 추천만 갱신하지 않음
            stats["kept_manual"] += 1
            continue
        data = dict(primary_topic=r.primary_topic, tags=[t.model_dump() for t in r.tags],
                    adoption=r.adoption.model_dump(), recommendation=r.recommendation.model_dump(),
                    engine=r.engine, needs_review=r.needs_review, review_reasons=r.review_reasons,
                    new_topic_suggestion=r.new_topic_suggestion)
        if rec:
            for k, v in data.items():
                setattr(rec, k, v)
            stats["updated"] += 1
        else:
            db.add(InterestRecord(participant_id=ctx.participant_id, event_id=ctx.event_id, **data))
            stats["created"] += 1
        stats["needs_review"] += r.needs_review
    db.commit()
    stats["llm"] = int(agent.llm.available)
    return dict(stats)


def resolve_answered(db: Session, question_norm: str, article_id: Optional[str] = None) -> int:
    """담당자가 답변을 승인(FR-197)하면 같은 질문의 '담당자 답변 필요' 항목을 내린다. 그 외 사유의 검토 항목은 그대로 둔다."""
    n = 0
    for r in db.scalars(select(InterestRecord)):
        rec = dict(r.recommendation or {})
        tag = next((t for t in (r.tags or []) if t.get("source") in ("pre_question", "known_question")), None)
        if rec.get("answer_status") != "담당자 답변 필요" or not tag or normalize_text(tag["evidence"]) != question_norm:
            continue
        rec["answer_status"] = "글로 안내 가능"
        rec["reason"] = "담당자가 승인한 답변 사용 (답변 모음)"
        r.recommendation = rec
        r.review_reasons = [x for x in (r.review_reasons or []) if not x.startswith(HUMAN_ANSWER_PREFIX)]
        r.needs_review = bool(r.review_reasons)
        n += 1
    db.commit()
    return n


def get_interest(db: Session, participant_id: str, event_id: str) -> Optional[InterestRecord]:
    return db.scalar(select(InterestRecord).where(InterestRecord.participant_id == participant_id,
                                                  InterestRecord.event_id == event_id))


def list_interests(db: Session, *, event_id=None, topic=None, needs_review=None) -> list[InterestRecord]:
    stmt = select(InterestRecord)
    if event_id:
        stmt = stmt.where(InterestRecord.event_id == event_id)
    if topic:
        stmt = stmt.where(InterestRecord.primary_topic == topic)
    if needs_review is not None:
        stmt = stmt.where(InterestRecord.needs_review == needs_review)
    return list(db.scalars(stmt.order_by(InterestRecord.event_id, InterestRecord.participant_id)))


def edit_interest(db: Session, rec: InterestRecord, topic: str, editor: str, note: Optional[str],
                  src: ParticipantView) -> InterestRecord:
    """FR-043 담당자 수정. 대표 관심사를 바꾸면 그 주제로 글을 다시 추천한다."""
    ref = load_reference()
    if topic not in ref.topic_names:
        raise ValueError(f"분류 체계에 없는 관심사: {topic}")
    db.add(InterestEdit(record_id=rec.id, before_topic=rec.primary_topic, after_topic=topic, note=note, editor=editor))
    from ai.retrieval.content_matcher import recommend
    ctx = src.get(rec.participant_id, rec.event_id)
    ref.learn_audience_topics(active_ai_articles(db))
    rec.primary_topic = topic
    rec.tags = [{"topic": topic, "source": "pre_question" if ctx and ctx.pre_event_question else "job_title",
                 "evidence": f"담당자 수정 ({editor})" + (f": {note}" if note else ""), "confidence": 1.0,
                 "inferred": False}] + [t for t in rec.tags if t["topic"] != topic]
    if ctx:
        rec.recommendation = recommend(ctx, topic, active_ai_articles(db), ref, as_of()).model_dump()
    rec.edited_by = editor
    # 주제를 고쳐도 질문에 대한 답이 생긴 것은 아니므로, 답변이 필요한 상태면 담당자 필요 항목으로 계속 남긴다
    need = (rec.recommendation or {}).get("answer_status") == "담당자 답변 필요"
    rec.needs_review = need
    rec.review_reasons = [HUMAN_ANSWER_PREFIX + ("관련 발행 글이 없어 추천하지 않음" if not (rec.recommendation or {}).get("article_id")
                                                 else "추천 글이 질문에 직접 답하는지 확인 필요 (제목만으로는 판단 불가)")] if need else []
    db.commit()
    run_profiles(db, src, participant_id=rec.participant_id)      # 누적 프로필에도 반영 (FR-043)
    return rec


def unmet_interests(db: Session, limit: int = 30) -> dict:
    """FR-051 미충족 관심사: 향후 콘텐츠 기획에 쓰도록 '답하는 글이 없는 질문'을 묶어서 보여 준다.
    - 답하는 글이 없는 질문: 담당자 답변이 필요한 질문을 같은 문장끼리 묶어 참가자 수·행사·관련 글(참고)과 함께
    - 주제별 미충족 질문 수, 발행 글이 아예 없는 주제, 에이전트가 제안한 새 주제
    담당자가 답변을 승인한 질문(FR-195)은 '글로 안내 가능'이 되어 여기서 빠진다."""
    ref = load_reference()
    questions: dict[str, dict] = {}
    no_article = Counter()
    suggestions = Counter()
    classify_failed: list[str] = []
    for r in db.scalars(select(InterestRecord)):
        rec = r.recommendation or {}
        if r.primary_topic != UNCLASSIFIED and not rec.get("article_id"):
            no_article[r.primary_topic] += 1
        if r.new_topic_suggestion:
            suggestions[r.new_topic_suggestion] += 1
        if r.primary_topic == UNCLASSIFIED and len(classify_failed) < 5:
            classify_failed.append(r.participant_id)
        tag = next((t for t in (r.tags or []) if t.get("source") in ("pre_question", "known_question")), None)
        if not tag or rec.get("answer_status") != "담당자 답변 필요":
            continue
        key = normalize_text(tag["evidence"])
        q = questions.setdefault(key, {"question": tag["evidence"], "topic": r.primary_topic, "participants": set(),
                                       "events": set(), "related_article": None, "reason": None})
        q["participants"].add(r.participant_id)
        q["events"].add(r.event_id)
        if rec.get("title") and not q["related_article"]:
            q["related_article"] = {"article_id": rec.get("article_id"), "title": rec["title"]}
        q["reason"] = q["reason"] or rec.get("reason")
    rows = sorted(questions.values(), key=lambda q: (-len(q["participants"]), q["question"]))
    by_topic = Counter()
    for q in rows:
        by_topic[q["topic"]] += len(q["participants"])
    covered = {a.topic for a in db.scalars(select(Article).where(Article.status == "active"))}
    return {
        "답하는 글이 없는 질문": [{"question": q["question"], "topic": q["topic"], "participants": len(q["participants"]),
                              "events": sorted(q["events"]), "related_article": q["related_article"],
                              "reason": q["reason"]} for q in rows[:limit]],
        "주제별 미충족 질문 수": by_topic.most_common(),
        "추천 글 없는 관심사": no_article.most_common(),
        "발행 글이 없는 주제": [t for t in ref.topic_names if t not in covered],
        "새 주제 제안": suggestions.most_common(),
        "분류하지 못한 참가자(예시)": classify_failed,
    }
# ---------------------------------------------------------------- 참가자 누적 관심사 프로필
def run_profiles(db: Session, src: ParticipantView, participant_id: Optional[str] = None,
                 send_date: Optional[date] = None, event_id: Optional[str] = None, force: bool = False) -> dict:
    """참가자별 전체 이력으로 누적 프로필을 만들어 저장한다 (설계서 §05).
    - 입력(질문·설문·참석·행사)이 이전 분석과 같으면 건너뛴다 (force=True 면 다시 분석). 새 신청자·바뀐 사람만 분석된다.
    - LLM이 필요했지만 실패했고 이전에 정상 저장된 결과가 있으면 이전 결과를 유지한다.
    - event_id 를 주면 그 행사에 신청한 사람만 대상이 된다 (그 사람의 다른 행사 이력도 함께 분석)."""
    in_event = {r.participant_id for r in src.rows if r.event_id == event_id} if event_id else None
    by_person: dict[str, list] = defaultdict(list)
    for r in src.rows:
        if participant_id in (None, r.participant_id) and (in_event is None or r.participant_id in in_event):
            by_person[r.participant_id].append(r)
    agent = build_agent(db, send_date)
    stats = Counter()
    for pid, recs in by_person.items():
        if not any(r.pre_event_question or (r.survey and r.survey.desired_topic) for r in recs):
            stats["skipped_no_evidence"] += 1
            continue
        row = db.get(InterestProfileRecord, pid)
        # 담당자가 고친 관심사(FR-043): 가장 최근 수정을 핵심 관심사로 반영하고, 수정이 바뀌면 재분석한다
        edits = list(db.scalars(select(InterestRecord).where(InterestRecord.participant_id == pid,
                                                             InterestRecord.edited_by.is_not(None))
                                .order_by(InterestRecord.updated_at)))
        fp = input_fingerprint(recs, agent.ref)
        if edits:
            fp = hashlib.sha1((fp + json.dumps([[e.event_id, e.primary_topic, e.edited_by] for e in edits],
                                               ensure_ascii=False)).encode()).hexdigest()
        if row and row.input_hash == fp and not row.llm_failed and not force:
            stats["skipped_unchanged"] += 1
            continue
        prof = build_profile(recs, agent)
        if edits:
            last = edits[-1]
            note = next((x.note for x in db.scalars(select(InterestEdit).where(InterestEdit.record_id == last.id)
                                                    .order_by(InterestEdit.edited_at.desc()))), None)
            prof = apply_manual_edit(prof, agent.ref, last.primary_topic, last.edited_by, note)
        if row and prof.llm_failed and not row.llm_failed:
            # 실패한 분석으로 정상 결과를 덮어쓰지는 않되, 최신 이력이 반영되지 않았음을 담당자 필요 항목으로 남긴다
            stale = dict(row.profile or {})
            if edits and stale:                     # 담당자 수정은 LLM 과 무관하게 이전 결과 위에 반영한다 (FR-043)
                last = edits[-1]
                note_ = next((x.note for x in db.scalars(select(InterestEdit).where(InterestEdit.record_id == last.id)
                                                         .order_by(InterestEdit.edited_at.desc()))), None)
                stale = apply_manual_edit(InterestProfile.model_validate(stale), agent.ref, last.primary_topic,
                                          last.edited_by, note_).model_dump(mode="json")
                row.primary_interest_id = next((e["interest_id"] for e in stale["interests"] if e["role"] == "primary"), None)
            note = "최신 이력 분석에 실패(LLM)해 이전 결과를 유지함 → 재분석 필요"
            stale["review_reasons"] = [r for r in stale.get("review_reasons", []) if r != note] + [note]
            stale["requires_review"] = True
            row.profile, row.requires_review = stale, True
            stats["kept_previous"] += 1
            continue
        data = dict(taxonomy_version=prof.taxonomy_version, profile=prof.model_dump(mode="json"),
                    primary_interest_id=next((e.interest_id for e in prof.interests if e.role == "primary"), None),
                    requires_review=prof.requires_review, llm_failed=prof.llm_failed, input_hash=fp)
        if row:
            for k, v in data.items():
                setattr(row, k, v)
            stats["updated"] += 1
        else:
            db.add(InterestProfileRecord(participant_id=pid, **data))
            stats["created"] += 1
        stats["requires_review"] += prof.requires_review
    db.commit()
    stats["llm"] = int(agent.llm.available)
    return dict(stats)


def auto_analyze(engine, event_id: Optional[str] = None) -> None:
    """명단·설문이 들어온 뒤 백그라운드에서 호출: 새 신청자·바뀐 사람의 관심사와 누적 프로필을 분석한다.
    실패해도 업로드 결과에는 영향이 없고(예외를 삼키고 로그만 남김, 개인정보는 로그에 남기지 않음) 이전 결과가 유지된다.
    REAX_AUTO_ANALYZE=0 이면 하지 않는다."""
    if os.getenv("REAX_AUTO_ANALYZE", "1") == "0":
        return
    try:
        with Session(engine) as db:
            src = ParticipantView(db.connection())
            run_interests(db, src, event_id)
            run_profiles(db, src, event_id=event_id)
    except Exception as e:  # noqa: BLE001
        log.warning("관심사 자동 분석 실패: %s", type(e).__name__)


# ---------------------------------------------------------------- 필요한 사람만 분석 (새 참가자·새 행사·새 설문)
def needing_analysis(db: Session, src: ParticipantView, only: Optional[set] = None, retry: bool = False) -> set:
    """분석 결과가 없는 참여 기록이 있거나(새 참가자·새 행사 참석), 질문·설문·참석이 바뀌어 누적 프로필이 낡은 참가자.
    AI 가 켜져 있으면 AI 없이(또는 실패해) 규칙만으로 남은 결과도 다시 분석한다. AI 가 꺼져 있으면 그런 사람은 다시 시도하지 않는다."""
    ai = retry or LLMClient().available       # retry: 저장된 AI 답이 새로 들어와 다시 해 볼 때
    have = {(str(p), e) for p, e in db.execute(select(InterestRecord.participant_id, InterestRecord.event_id))}
    need = {r.participant_id for r in src.rows if (r.participant_id, r.event_id) not in have}
    if ai:                                                     # AI 없이 분석된 행사 결과 (담당자가 고친 것은 제외)
        for rec in db.scalars(select(InterestRecord).where(InterestRecord.edited_by.is_(None))):
            if any("LLM 미사용" in x for x in (rec.review_reasons or [])):
                need.add(str(rec.participant_id))
    for item in pending_profiles(db, src):
        row = db.get(InterestProfileRecord, item["participant_id"])
        stuck = item["reason"] == "llm_failed" or bool(row and any("재분석 필요" in x for x in (row.profile or {}).get("review_reasons", [])))
        if stuck and not ai:
            continue
        need.add(item["participant_id"])
    return need if only is None else need & only


def analyze_needed(db: Session, src: ParticipantView, only: Optional[set] = None, retry: bool = False) -> dict:
    """필요한 사람만 분석한다. 이미 최신이면 아무것도 하지 않는다."""
    need = needing_analysis(db, src, only, retry)
    if need:
        run_interests(db, src, participant_ids=need)
        for pid in sorted(need):
            run_profiles(db, src, participant_id=pid)
    return {"analyzed": len(need)}


def ai_status(db: Session) -> dict:
    """AI(LLM)가 켜져 있는지와, AI 없이 분석돼 남아 있는 결과 수."""
    llm = LLMClient()
    stale = sum(1 for r in db.scalars(select(InterestRecord)) if any("LLM 미사용" in x for x in (r.review_reasons or [])))
    ai_used = sum(1 for r in db.scalars(select(InterestRecord.engine)) if r in ("rules+llm",))
    return {"enabled": llm.available, "provider": llm.provider if llm.available else None,
            "model": llm.model if llm.available else None, "ai_records": ai_used, "rules_only_waiting": stale,
            "saved_answers": db.scalar(select(func.count()).select_from(LLMAnalysisCache))}


def startup_analyze(engine) -> None:
    """서버가 뜰 때 빠진 분석을 채운다 (새로 만든 DB 에서도 참가자 상세에 관심사가 보이게). 실패해도 서버는 계속 돈다."""
    if os.getenv("REAX_STARTUP_ANALYZE", "1") == "0" or os.getenv("REAX_AUTO_ANALYZE", "1") == "0":
        return
    try:
        with Session(engine) as db:
            added = load_llm_cache(db)
            done = analyze_needed(db, ParticipantView(db.connection()), retry=added > 0)
            db.commit()
            if done["analyzed"]:
                log.warning("관심사 분석이 빠진 참가자 %d명을 분석했습니다", done["analyzed"])
    except Exception as e:  # noqa: BLE001
        log.warning("시작 시 관심사 분석을 건너뜁니다: %s", type(e).__name__)


def get_profile(db: Session, participant_id: str) -> Optional[InterestProfileRecord]:
    return db.get(InterestProfileRecord, participant_id)


def list_profiles(db: Session, *, needs_review: Optional[bool] = None,
                  interest_id: Optional[str] = None) -> list[InterestProfileRecord]:
    stmt = select(InterestProfileRecord)
    if needs_review is not None:
        stmt = stmt.where(InterestProfileRecord.requires_review == needs_review)
    if interest_id:
        stmt = stmt.where(InterestProfileRecord.primary_interest_id == interest_id)
    return list(db.scalars(stmt.order_by(InterestProfileRecord.participant_id)))


def stored_interest_profile(conn, participant_id) -> Optional[dict]:
    """회원 상세 API에 붙이는 저장된 누적 관심사 프로필 (읽기 전용, 없으면 None)."""
    t = InterestProfileRecord.__table__
    return conn.execute(select(t.c.profile).where(t.c.participant_id == str(participant_id))).scalar()


def pending_profiles(db: Session, src: ParticipantView) -> list[dict]:
    """분석이 필요한데 되어 있지 않은 참가자 (자동 분석 실패·서버 종료 등으로 누락된 경우도 여기에 남는다).
    reason: no_profile(프로필 없음) / stale(입력이 바뀜) / llm_failed(LLM 실패로 재시도 필요)"""
    ref = load_reference()
    by_person: dict[str, list] = defaultdict(list)
    for r in src.rows:
        by_person[r.participant_id].append(r)
    out = []
    for pid, recs in by_person.items():
        if not any(r.pre_event_question or (r.survey and r.survey.desired_topic) for r in recs):
            continue
        row = db.get(InterestProfileRecord, pid)
        if row is None:
            reason = "no_profile"
        elif row.llm_failed:
            reason = "llm_failed"
        else:
            edits = list(db.scalars(select(InterestRecord).where(InterestRecord.participant_id == pid,
                                                                 InterestRecord.edited_by.is_not(None))
                                    .order_by(InterestRecord.updated_at)))
            fp = input_fingerprint(recs, ref)
            if edits:
                fp = hashlib.sha1((fp + json.dumps([[e.event_id, e.primary_topic, e.edited_by] for e in edits],
                                                   ensure_ascii=False)).encode()).hexdigest()
            if row.input_hash == fp:
                continue
            reason = "stale"
        out.append({"participant_id": pid, "reason": reason})
    return out
