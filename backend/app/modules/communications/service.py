"""메일 초안 생성·미리보기·수정·재생성, 답변 모음.

발송 대상 최종 판단·승인·가상 발송·기한 계산은 C 담당이다. B는 '보낼 수 있는 초안'과
'보내면 안 되는 이유(excluded/blocked/needs_answer)'를 만들어 넘긴다.
"""
from __future__ import annotations

import app.core.config  # noqa: F401  (저장소 최상위를 sys.path 에 추가해 ai 패키지를 불러옴)

import re
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ai.agents import draft_writer as W
from ai.clients.llm import LLMClient
from ai.context.reference import normalize_text
from ai.validators.writing_policy import NEEDS_ANSWER_MARK, check
from app.core.config import as_of
from app.modules.communications import history, schedule
from app.modules.communications.models import AnswerEntry, ContentDelivery, Draft, DraftRevision, MaterialsApproval
from app.modules.content.models import Article, InterestRecord
from app.modules.participants.b_view import ParticipantView
from app.workflows.screen_text import clean_all  # 화면에 요구사항 번호를 내보내지 않음 — C 한지원 (김선화 확인 필요)

FROM = {"thank_you": "marketing@ieumlearning.example", "custom": "marketing@ieumlearning.example",
        "answer": "marketing@ieumlearning.example", "regular": "news@ieumlearning.example",
        "newsletter": "news@ieumlearning.example"}
PERSONAL = ("thank_you", "custom", "answer")          # 마케팅본부장 명의 (FR-074)
BULK = ("regular", "newsletter")                       # 이음러닝 명의, 회차 단위


def _ref(a: Optional[Article]) -> Optional[W.ArticleRef]:
    return W.ArticleRef(a.article_id, a.title, a.url, a.topic, a.channel, a.published_at) if a else None


INDIVIDUAL_PREFIX = "한 통씩 확인 필요: "


def individual_reasons(ctx, policy: Optional[dict]) -> list[str]:
    """메일 정책 §6: 대표·임원, 설문에서 연락을 요청한 분, 검사 경고가 난 메일은 문안 일괄 승인이 아니라 한 통씩 확인한다."""
    from ai.context.reference import load_reference
    why = []
    if ctx is not None:
        if (ctx.job_title or "") in set(load_reference().executive_titles):
            why.append("대표·임원")
        if ctx.survey and ctx.survey.contact_requested:
            why.append("설문에서 연락을 요청함")
    if policy and policy.get("warnings"):
        why.append("글쓰기 기준 경고")
    return [INDIVIDUAL_PREFIX + " · ".join(why)] if why else []


def materials_approved(db: Session, event_id: str) -> bool:
    """FR-060 강사가 발표 자료 공유를 승인한 행사인가. 기록이 없으면 승인 전으로 본다."""
    row = db.get(MaterialsApproval, event_id)
    return bool(row and row.approved)


def approved_answer(db: Session, question: Optional[str]) -> Optional[AnswerEntry]:
    if not question:
        return None
    return db.scalar(select(AnswerEntry).where(AnswerEntry.question_norm == normalize_text(question),
                                               AnswerEntry.status == "approved").order_by(AnswerEntry.id.desc()))


# ---------------------------------------------------------------- 저장 공통
def _find(db: Session, kind: str, email: str, event_id: Optional[str], issue: Optional[date],
          participant_id: Optional[str] = None) -> Optional[Draft]:
    # 행사 메일은 사람 기준으로 먼저 찾는다: 동일인 병합으로 이메일이 바뀌어도 같은 행사에 두 통이 생기지 않는다 (FR-059·073)
    if participant_id and event_id:
        mine = list(db.scalars(select(Draft).where(Draft.kind == kind, Draft.participant_id == participant_id,
                                                   Draft.event_id == event_id).order_by(Draft.id)))
        if mine:
            return sorted(mine, key=lambda d: (d.sent_at is None, d.recipient_email != email))[0]   # 보낸 것 → 같은 이메일 순
    stmt = select(Draft).where(Draft.kind == kind, Draft.recipient_email == email)
    stmt = stmt.where(Draft.event_id == event_id) if event_id else stmt.where(Draft.issue_date == issue)
    return db.scalar(stmt)


def _save(db: Session, c: W.DraftContent, *, participant_id: Optional[str], email: str, event_id: Optional[str],
          issue: Optional[date], actor: str, action: str, existing: Optional[Draft] = None,
          scheduled_at: Optional[datetime] = None, deadline_at: Optional[datetime] = None) -> Optional[Draft]:
    d = existing or _find(db, c.kind, email, event_id, issue, participant_id)
    if d and d.sent_at and action == "generate":
        return d                                      # 이미 발송 처리된 초안은 다시 만들지 않는다 (FR-059 한 번만)
    if d and not d.sent_at and d.recipient_email != email:
        d.recipient_email = email                     # 받는 사람 주소가 바뀌면 다시 승인 (정책 §6)
        d.approved_by = d.approved_at = None
    if d and d.edited_by and action == "generate":
        if scheduled_at and not d.scheduled_send_at:
            d.scheduled_send_at = scheduled_at
        if deadline_at and not d.deadline_at:
            d.deadline_at = deadline_at
        return None                                   # 담당자가 고친 초안은 자동 생성이 덮어쓰지 않는다
    if d and action == "generate" and (d.subject, d.body, d.status, list(d.article_ids or [])) == \
            (c.subject, c.body, c.status, c.article_ids):
        d.reasons, d.personalization, d.policy = c.reasons, c.personalization, c.policy
        if scheduled_at:
            d.scheduled_send_at = scheduled_at
        if deadline_at:
            d.deadline_at = deadline_at
        return d                                      # 내용이 같으면 버전·이력을 늘리지 않는다 (재실행 안전)
    if not d:
        d = Draft(kind=c.kind, participant_id=participant_id, recipient_email=email, event_id=event_id,
                  issue_date=issue, version=0)
        db.add(d)
    d.subject, d.body, d.status, d.reasons = c.subject, c.body, c.status, c.reasons
    d.article_ids, d.personalization, d.policy = c.article_ids, c.personalization, c.policy
    if scheduled_at:
        d.scheduled_send_at = scheduled_at
    if deadline_at:
        d.deadline_at = deadline_at
    d.version = (d.version or 0) + 1
    d.approved_by = d.approved_at = None              # 문안·받는 사람이 바뀌면 다시 승인 (정책 §6)
    if action == "regenerate":
        d.edited_by = None
    db.flush()
    db.add(DraftRevision(draft_id=d.id, version=d.version, action=action, subject=d.subject, body=d.body, editor=actor))
    db.execute(delete(ContentDelivery).where(ContentDelivery.draft_id == d.id))
    if d.status != "excluded":
        for aid in d.article_ids:                      # FR-085 전달 글 기록
            db.add(ContentDelivery(recipient_email=email, participant_id=participant_id, article_id=aid,
                                   draft_id=d.id, kind=c.kind, issue_date=issue))
    return d


# ---------------------------------------------------------------- 감사 메일
def generate_thank_you(db: Session, src: ParticipantView, event_id: str, actor: str, action="generate") -> Counter:
    """FR-057~061 감사 메일 초안. 행사가 끝난 뒤에만, 참석자 전원에게, 사람당 한 통만 만든다.
    발송 예정은 행사 다음 날 오전(FR-059). 발표 자료 링크는 강사 승인 시에만(FR-060), 설문 링크는 항상(FR-061)."""
    row = src.events.get(event_id)
    if row is None:
        raise ValueError(f"등록되지 않은 행사입니다: {event_id}")
    if not schedule.event_ended(row.event_date, row.ended_at, as_of()):
        raise ValueError("행사가 아직 종료되지 않아 감사 메일 초안을 만들 수 없습니다")
    ev, companies, stats = src.event_info(event_id), src.companies(), Counter()
    ok, at = materials_approved(db, event_id), schedule.scheduled_send_at(row.event_date)
    for ctx in src.for_event(event_id):
        if ctx.attended is not True:                   # FR-058 참석자 전원
            continue
        c = W.write_thank_you(ev, src.recipient(ctx), src.sender_name, companies, materials_approved=ok)
        c.reasons += individual_reasons(ctx, c.policy)                    # 대표·임원 등은 한 통씩 확인 (정책 §6)
        past = history.past_sent_on(db, event_id)
        if past:                                                          # 이 시스템 전에 이미 보낸 행사는 다시 보내지 않는다 (FR-059 한 번만)
            c.status, c.reasons = "excluded", [history.past_reason(past)]
        d = _save(db, c, participant_id=ctx.participant_id, email=ctx.email, event_id=event_id, issue=None,
                  actor=actor, action=action, scheduled_at=at)
        stats["sent_kept" if d and d.sent_at else (d.status if d else "kept_manual")] += 1
    db.commit()
    return stats


# ---------------------------------------------------------------- 맞춤 연락 · 답변 메일
def _approved(db: Session, question: Optional[str]) -> Optional[W.ApprovedAnswer]:
    ans = approved_answer(db, question)
    if not ans:
        return None
    return W.ApprovedAnswer(ans.answer_text, _ref(db.get(Article, ans.article_id)) if ans.article_id else None,
                            ans.field_answer_by)


def _custom_content(db: Session, src: ParticipantView, ctx, rec: Optional[InterestRecord]) -> W.DraftContent:
    rec_d = (rec.recommendation if rec else {}) or {}
    art = db.get(Article, rec_d["article_id"]) if rec_d.get("article_id") else None
    return W.write_custom(src.event_info(ctx.event_id), src.recipient(ctx), question=ctx.pre_event_question,
                          topic=rec.primary_topic if rec else None, recommendation=_ref(art),
                          answer_status=rec_d.get("answer_status", "담당자 답변 필요"),
                          adoption_level=(rec.adoption or {}).get("level", "none") if rec else "none",
                          approved_answer=_approved(db, ctx.pre_event_question), sender_name=src.sender_name,
                          other_companies=src.companies())


def _individual_content(db: Session, src: ParticipantView, ctx) -> Optional[W.DraftContent]:
    """참석자 한 명의 개별 메일. 동의자 → 맞춤 연락(질문이 없어도), 미동의 질문자 → 답변 메일, 그 외는 감사 메일만 (정책 §2)."""
    if ctx.marketing_consent is True:
        rec = db.scalar(select(InterestRecord).where(InterestRecord.participant_id == ctx.participant_id,
                                                     InterestRecord.event_id == ctx.event_id))
        return _custom_content(db, src, ctx, rec)
    if ctx.pre_event_question:
        return W.write_answer(src.event_info(ctx.event_id), src.recipient(ctx), question=ctx.pre_event_question,
                              approved_answer=_approved(db, ctx.pre_event_question), sender_name=src.sender_name,
                              other_companies=src.companies())
    return None


REPEAT_PREFIX = "반복 연락 제한: "


def repeat_block(db: Session, participant_id: str, event_id: str) -> Optional[str]:
    """FR-071·075 다른 행사의 개별 연락(맞춤·답변)이 최근에 나갔는데 회신 기록이 없으면 새 개별 연락을 막는다.
    회신 기록은 아직 연결되지 않아 회신이 없는 것으로 본다 → 담당자가 확인하고 풀어야 한다."""
    since = schedule.now() - timedelta(days=schedule.REPEAT_BLOCK_DAYS)
    prev = db.scalar(select(Draft).where(Draft.participant_id == participant_id, Draft.kind.in_(("custom", "answer")),
                                         Draft.event_id != event_id, Draft.sent_at.is_not(None), Draft.sent_at >= since)
                     .order_by(Draft.sent_at.desc()))
    if not prev:
        return None
    return (f"{REPEAT_PREFIX}{prev.sent_at.date().isoformat()}에 다른 행사({prev.event_id}) 개별 연락을 보냈고 회신 기록이 없음 "
            f"→ {schedule.REPEAT_BLOCK_DAYS}일 안에는 반복 연락하지 않음. 담당자 확인 필요")


def _finish_individual(db: Session, ctx, c: W.DraftContent) -> None:
    """개별 메일 공통 마무리: 한 통씩 확인 사유, 반복 연락 제한."""
    c.reasons += individual_reasons(ctx, c.policy)
    block = repeat_block(db, ctx.participant_id, ctx.event_id)
    if block:
        c.reasons.append(block)
        if c.status == "ready":
            c.status = "blocked"


def generate_custom(db: Session, src: ParticipantView, event_id: str, actor: str) -> Counter:
    """FR-064~075 참석자별 개별 메일. 동의자 전원에게 맞춤 연락(질문이 없어도), 미동의 질문자에게는 답변 메일.
    발송 예정은 행사 후 영업일 3일째 09:00, 행사 후 7일을 넘기면 보내지 않는다 (FR-069·070). 행사마다 한 통씩 (FR-073)."""
    row = src.events.get(event_id)
    if row is None:
        raise ValueError(f"등록되지 않은 행사입니다: {event_id}")
    at, dl = schedule.custom_target_at(row.event_date), schedule.custom_deadline_at(row.event_date)
    stats = Counter()
    for ctx in src.for_event(event_id):
        if ctx.attended is not True:
            continue
        c = _individual_content(db, src, ctx)
        keep = c.kind if c else None
        for old in db.scalars(select(Draft).where(Draft.kind.in_({"custom", "answer"} - {keep}), Draft.participant_id == ctx.participant_id,
                                                  Draft.event_id == event_id, Draft.sent_at.is_(None))):
            old.status, old.reasons = "excluded", ["수신 동의 상태가 바뀌어 다른 종류의 메일로 안내"]   # 한 행사에 개별 메일은 한 통
        if c is None:
            stats["skip_감사_메일만"] += 1
            continue
        if c.status == "excluded":
            stats["excluded"] += 1
            continue
        _finish_individual(db, ctx, c)
        d = _save(db, c, participant_id=ctx.participant_id, email=ctx.email, event_id=event_id, issue=None,
                  actor=actor, action="generate", scheduled_at=at, deadline_at=dl)
        stats[(f"{c.kind}:" + d.status) if d else "kept_manual"] += 1
    db.commit()
    return stats


def deliveries(db: Session, participant_id: Optional[str] = None, article_id: Optional[str] = None) -> list[dict]:
    """FR-085 콘텐츠 전달 이력: 참가자별(또는 글별)로 어떤 글을 어느 메일에 담아 언제 보냈는지. 보냈는지는 메일의 가상 발송 여부로 본다."""
    stmt = select(ContentDelivery, Draft).join(Draft, Draft.id == ContentDelivery.draft_id)
    if participant_id:
        stmt = stmt.where(ContentDelivery.participant_id == participant_id)
    if article_id:
        stmt = stmt.where(ContentDelivery.article_id == article_id)
    out = []
    for cd, d in db.execute(stmt.order_by(ContentDelivery.id)):
        a = db.get(Article, cd.article_id)
        out.append({"article_id": cd.article_id, "title": a.title if a else None, "url": a.url if a else None,
                    "kind": cd.kind, "event_id": d.event_id, "issue_date": cd.issue_date.isoformat() if cd.issue_date else None,
                    "draft_id": d.id, "draft_status": d.status, "sent": d.sent_at is not None,
                    "sent_at": d.sent_at.isoformat() if d.sent_at else None,
                    "participant_id": cd.participant_id, "recipient_email": None})   # 이메일은 내보내지 않는다
    return out


def contact_history(db: Session, src: ParticipantView, participant_id: str) -> dict:
    """FR-075 참가자의 연락 이력: 보낸·준비한 메일, 남긴 질문과 승인된 답변, 과거 연락·현장 메모, 반복 연락 제한 여부.
    새 개별 연락을 만들기 전에 중복을 확인하는 데 쓴다."""
    ctxs = [r for r in src.rows if r.participant_id == str(participant_id)]
    if not ctxs:
        raise LookupError("참가자를 찾을 수 없습니다")
    drafts = list(db.scalars(select(Draft).where(Draft.participant_id == str(participant_id)).order_by(Draft.id)))
    questions, contacts = [], []
    for c in sorted(ctxs, key=lambda r: r.event_date):
        if c.pre_event_question:
            a = approved_answer(db, c.pre_event_question)
            questions.append({"event_id": c.event_id, "question": c.pre_event_question,
                              "answer": a.answer_text if a else None, "answered_in_field_by": a.field_answer_by if a else None})
        contacts += src.contacts_for(c)
    first = ctxs[0]
    blocks = [b for b in (repeat_block(db, str(participant_id), c.event_id) for c in ctxs) if b]
    return {
        "participant_id": str(participant_id), "email_registered": bool(first.email),
        "mails": [{"draft_id": d.id, "kind": d.kind, "event_id": d.event_id,
                   "issue_date": d.issue_date.isoformat() if d.issue_date else None, "subject": d.subject, "status": d.status,
                   "scheduled_send_at": d.scheduled_send_at.isoformat() if d.scheduled_send_at else None,
                   "sent_at": d.sent_at.isoformat() if d.sent_at else None} for d in drafts],
        "questions": questions, "past_contacts": contacts, "deliveries": deliveries(db, str(participant_id)),
        "individual_contacts_sent": sum(1 for d in drafts if d.kind in ("custom", "answer") and d.sent_at),
        "repeat_blocked": bool(blocks), "repeat_reason": blocks[0] if blocks else None,
        "reply_tracking": False,        # 회신 기록은 아직 연결되지 않음 → 회신 없는 것으로 보고 반복 연락을 막는다
    }


# ---------------------------------------------------------------- 정기 콘텐츠
def _topic_rank(db: Session, participant_id: str) -> list[str]:
    recs = db.scalars(select(InterestRecord).where(InterestRecord.participant_id == participant_id)
                      .order_by(InterestRecord.event_id.desc())).all()
    ranked: list[str] = []
    for r in recs:
        for t in [r.primary_topic] + [x["topic"] for x in r.tags or []]:
            if t not in ranked and t != "분류 불가":
                ranked.append(t)
    return ranked


def _window_articles(db: Session, start: date, end: date) -> list[Article]:
    return list(db.scalars(select(Article).where(Article.status == "active", Article.published_at >= start,
                                                 Article.published_at < end).order_by(Article.published_at.desc())))


def _subscribers(src: ParticipantView) -> dict[str, W.Recipient]:
    """기존 뉴스레터 구독자. 행사 명단 밖의 구독자는 뉴스레터만 받는다 (정책 §2)."""
    return {s["email"].strip().lower(): W.Recipient("", s.get("name", ""), None, "", s["email"].strip().lower(), True)
            for s in src.meta.get("newsletter_subscribers", [])}


def _check_cadence(db: Session, issue: date) -> None:
    """FR-077 2주에 한 번: 이미 만든 다른 회차와 14일 미만으로 가까우면 만들지 않는다 (같은 회차를 다시 만드는 것은 허용)."""
    others = {d for d in db.scalars(select(Draft.issue_date).where(Draft.kind == "regular", Draft.issue_date.is_not(None)).distinct())
              if d != issue}
    near = sorted((o for o in others if abs((o - issue).days) < 14), key=lambda o: abs((o - issue).days))
    if near:
        raise ValueError(f"2주에 한 번만 보냅니다: 가까운 회차 {near[0]} 와 {abs((near[0] - issue).days)}일 차이입니다. "
                         f"회차는 14일 이상 간격이어야 합니다")


def generate_regular(db: Session, src: ParticipantView, issue: date, actor: str) -> Counter:
    """FR-076~084·203 격주 콘텐츠 레터. 회차 = 월요일, 직전 2주에 발행된 글만, 최대 3편, 이미 보낸 글 제외.
    받는 사람은 수신 동의 참가자 (이메일당 1통, FR-079·081). 기존 구독자는 뉴스레터만 받는다 (정책 §2).
    같은 날이 뉴스레터 날(첫째 월요일)이면 한 통으로 합친다 (정책 §3.6). 발송 예정은 회차 월요일 09:00."""
    if issue.weekday() != 0:
        raise ValueError("정기 콘텐츠 회차는 월요일이어야 합니다")
    _check_cadence(db, issue)
    start = issue - timedelta(days=14)
    window = _window_articles(db, start, issue)
    review_map = {k: v for k, v in src.meta.get("review_article_events", {}).items() if not k.startswith("_")}
    nxt, companies, stats = src.upcoming_event(issue), src.companies(), Counter()
    at = schedule.regular_send_at(issue)
    monthly: list[W.ArticleRef] = []
    if schedule.is_newsletter_day(issue):
        ns, ne = schedule.newsletter_window(issue)
        monthly = [_ref(a) for a in _window_articles(db, ns, ne)[:schedule.NEWSLETTER_MAX]]

    for ctx in src.consented_people():                 # 수신 동의 참가자 (이메일당 1명)
        email, r = ctx.email, src.recipient(ctx)
        sent = set(db.scalars(select(ContentDelivery.article_id).where(
            ContentDelivery.recipient_email == email,
            (ContentDelivery.issue_date.is_(None)) | (ContentDelivery.issue_date != issue))))
        attended = src.attended_events(ctx.participant_id)
        pool = [a for a in window if a.article_id not in sent
                and (a.topic != "행사 후기" or review_map.get(a.article_id) in attended)]
        rank = _topic_rank(db, ctx.participant_id)
        pool = [a for a in pool if a.topic in rank or a.topic == "행사 후기"]
        pool.sort(key=lambda a: (rank.index(a.topic) if a.topic in rank else 99, -a.published_at.toordinal()))
        c = W.write_regular(issue, r, [_ref(a) for a in pool], next_event=nxt, other_companies=companies,
                            monthly=[m for m in monthly if m.article_id not in sent])
        d = _save(db, c, participant_id=ctx.participant_id, email=email, event_id=None, issue=issue, actor=actor,
                  action="generate", scheduled_at=at)
        if monthly and d and d.status != "excluded":      # 같은 날 뉴스레터는 이 메일에 합쳤으므로 따로 만들지 않는다
            for n in db.scalars(select(Draft).where(Draft.kind == "newsletter", Draft.recipient_email == email,
                                                    Draft.issue_date == issue, Draft.sent_at.is_(None))):
                n.status, n.reasons = "excluded", ["같은 날 정기 콘텐츠에 합쳐 한 통으로 보냄 (정책 §3.6)"]
        stats[d.status if d else "kept_manual"] += 1
    db.commit()
    stats["window"] = f"{start} ~ {issue - timedelta(days=1)} 발행 {len(window)}편"  # type: ignore[assignment]
    return stats


def generate_newsletter(db: Session, src: ParticipantView, issue: date, actor: str) -> Counter:
    """정책 §3.5 뉴스레터: 매월 첫째 월요일 09:00, 전월에 발행한 글(최대 5편), 모두 같은 내용.
    받는 사람 = 기존 구독자 + 수신 동의 참가자 (같은 이메일은 한 통, FR-079). 같은 날 정기 콘텐츠를 받는 사람은 그 메일에 합쳐 따로 만들지 않는다."""
    if not schedule.is_newsletter_day(issue):
        raise ValueError("뉴스레터 회차는 매월 첫째 월요일이어야 합니다 (정책 §3.5)")
    ns, ne = schedule.newsletter_window(issue)
    arts = [_ref(a) for a in _window_articles(db, ns, ne)[:schedule.NEWSLETTER_MAX]]
    at, companies, stats = schedule.regular_send_at(issue), src.companies(), Counter()
    people: dict[str, tuple[Optional[str], W.Recipient]] = {e: (None, r) for e, r in _subscribers(src).items()}
    for ctx in src.consented_people():
        people[ctx.email.strip().lower()] = (ctx.participant_id, src.recipient(ctx))
    for email, (pid, r) in people.items():
        merged = db.scalar(select(Draft.id).where(Draft.kind == "regular", Draft.recipient_email == r.email,
                                                  Draft.issue_date == issue, Draft.status != "excluded"))
        if merged:
            stats["merged_into_regular"] += 1
            continue
        c = W.write_newsletter(issue, r, arts, other_companies=companies)
        d = _save(db, c, participant_id=pid, email=r.email, event_id=None, issue=issue, actor=actor, action="generate",
                  scheduled_at=at)
        stats[d.status if d else "kept_manual"] += 1
    db.commit()
    stats["window"] = f"{ns} ~ {ne - timedelta(days=1)} 발행 {len(arts)}편"  # type: ignore[assignment]
    return stats


# ---------------------------------------------------------------- 미리보기·수정·재생성
def _recipient_for(src: ParticipantView, d: Draft) -> W.Recipient:
    if d.participant_id and d.event_id:
        return src.recipient(src.get(d.participant_id, d.event_id))
    if d.participant_id:
        ctx = next((c for c in src.consented_people() if c.participant_id == d.participant_id), None)
        if ctx:
            return src.recipient(ctx)
    sub = _subscribers(src).get((d.recipient_email or "").lower())
    return sub or W.Recipient("", "", None, "", d.recipient_email, True)


def preview(db: Session, src: ParticipantView, d: Draft) -> dict:
    """FR-098 수신자·제목·본문·링크·발신 명의. 이 시점에만 이름·직함을 결합한다 (NFR-006)."""
    r = _recipient_for(src, d)
    sender = src.sender_name if d.kind in PERSONAL else "이음러닝"
    subject, body = W.render(d.subject, r, sender), W.render(d.body, r, sender)
    arts = [db.get(Article, a) for a in d.article_ids]
    return {
        "draft_id": d.id, "kind": d.kind, "status": d.status, "reasons": clean_all(d.reasons), "version": d.version,
        "from": f"{W.SENDER_TITLE} {sender} <{FROM[d.kind]}>" if d.kind in PERSONAL else f"이음러닝 <{FROM[d.kind]}>",
        "to": f"{W.salutation(r)} <{d.recipient_email}>", "subject": subject, "body": body,
        "links": re.findall(r"https?://\S+", body),
        "articles": [{"article_id": a.article_id, "title": a.title, "url": a.url, "published_at": a.published_at.isoformat()}
                     for a in arts if a],
        "personalization": d.personalization, "policy": d.policy,
    }


def _recompute_status(src: ParticipantView, d: Draft, rep, db_for_block: Optional[Session] = None) -> None:
    reasons = []
    if NEEDS_ANSWER_MARK in d.body:
        d.status = "needs_answer"
        reasons.append("담당자 답변 필요")
    elif not rep.passed:
        d.status = "blocked"
        reasons.append("글쓰기 기준 위반: " + ", ".join(sorted({x.rule for x in rep.violations if x.severity == 'error'})))
    else:
        d.status = "ready"
    if d.kind == "thank_you" and d.event_id:
        ev = src.event_info(d.event_id)
        # 발표 자료 링크는 본문에 자료 안내가 들어 있을 때만 확인한다 (강사 승인 전에는 자료 문단이 없다, FR-060)
        checks = (("발표 자료", ev.materials_url),) if "발표 자료" in d.body else ()
        missing = [n for n, u in (*checks, ("만족도 설문", ev.survey_url)) if not u]
        if missing:
            d.status = "blocked"
            reasons.append(f"{'·'.join(missing)} 링크가 비어 있어 승인할 수 없음")
    d.reasons = reasons + individual_reasons(src.get(d.participant_id, d.event_id) if d.participant_id else None, d.policy)
    if d.kind in ("custom", "answer") and d.participant_id and d.event_id and not d.sent_at:
        block = repeat_block(db_for_block, d.participant_id, d.event_id) if db_for_block is not None else None
        if block:
            d.reasons.append(block)
            if d.status == "ready":
                d.status = "blocked"
    if not W.valid_email(d.recipient_email):                             # 연락처 확인 필요 (정책 §2)
        d.status = "blocked"
        d.reasons.append(W.CONTACT_REASON)


def edit(db: Session, src: ParticipantView, d: Draft, subject: Optional[str], body: Optional[str], editor: str) -> Draft:
    """FR-096 담당자 수정 → 정책 재검사 → 이력 기록. 제품명 표기는 자동 교정한다."""
    if d.sent_at:
        raise ValueError("이미 발송 처리된 초안은 수정할 수 없습니다")
    if d.status == "excluded":
        raise ValueError("발송 제외된 초안은 수정할 수 없습니다. 재생성하거나 대상 조건을 확인하세요")
    if subject is not None:
        d.subject = subject
    if body is not None:
        d.body = body
    r = _recipient_for(src, d)
    sender = src.sender_name if d.kind in PERSONAL else "이음러닝"
    rep = check(W.render(d.subject, r, sender), W.render(d.body, r, sender), kind=d.kind,
                marketing_consent=r.marketing_consent, recipient_company=r.company,
                other_companies=src.companies(), known_title=bool(r.job_title))
    if rep.fixed_body:
        d.body = check(d.subject, d.body).fixed_body or d.body
    if rep.fixed_subject:
        d.subject = check(d.subject, d.body).fixed_subject or d.subject
    rep = check(W.render(d.subject, r, sender), W.render(d.body, r, sender), kind=d.kind,
                marketing_consent=r.marketing_consent, recipient_company=r.company,
                other_companies=src.companies(), known_title=bool(r.job_title))
    d.policy = rep.to_dict()
    _recompute_status(src, d, rep, db)
    d.version += 1
    d.approved_by = d.approved_at = None              # 수정하면 다시 승인 (정책 §6)
    d.edited_by = editor
    db.add(DraftRevision(draft_id=d.id, version=d.version, action="edit", subject=d.subject, body=d.body, editor=editor))
    db.commit()
    return d


def regenerate(db: Session, src: ParticipantView, d: Draft, actor: str, polish: bool = False) -> Draft:
    """FR-097 새 초안 생성 (담당자 수정본도 교체, 이전 버전은 이력에 남음)."""
    if d.sent_at:
        raise ValueError("이미 발송 처리된 초안은 다시 만들 수 없습니다")
    if d.kind == "thank_you":
        ctx = src.get(d.participant_id, d.event_id)
        c = W.write_thank_you(src.event_info(d.event_id), src.recipient(ctx), src.sender_name, src.companies(),
                              materials_approved=materials_approved(db, d.event_id))
    elif d.kind in ("custom", "answer"):
        ctx = src.get(d.participant_id, d.event_id)
        c = _individual_content(db, src, ctx)
        if c is None or c.status == "excluded":
            raise ValueError("지금 기준으로는 보낼 대상이 아닙니다: " + ("; ".join(c.reasons) if c else "수신 미동의이고 질문이 없음 → 감사 메일만"))
        _finish_individual(db, ctx, c)
        d.kind = c.kind                                       # 수신 동의가 바뀌었으면 맞춤 연락 ↔ 답변 메일 전환
    elif d.kind == "newsletter":
        generate_newsletter(db, src, d.issue_date, actor)
        db.refresh(d)
        return d
    else:
        generate_regular(db, src, d.issue_date, actor)
        db.refresh(d)
        return d
    if polish:
        c = W.polish(c, _recipient_for(src, d), src.sender_name, LLMClient(), src.companies())
    _save(db, c, participant_id=d.participant_id, email=d.recipient_email, event_id=d.event_id, issue=d.issue_date,
          actor=actor, action="regenerate", existing=d)
    db.commit()
    return d


# ---------------------------------------------------------------- 답변 모음
def create_answer(db: Session, *, question: str, answer_text: str, author: str, author_role: str,
                  topic: Optional[str] = None, article_id: Optional[str] = None,
                  field_answer_by: Optional[str] = None, event_id: Optional[str] = None) -> AnswerEntry:
    rep = check("답변", "{님}\n\n" + answer_text)        # 답변 문장도 글쓰기 기준(문체·표현) 검사
    bad = [v.message for v in rep.violations if v.rule in ("공식 문체", "과장 표현", "재촉 표현", "공식 서비스명", "고객사 정보", "느낌표", "이모지") and v.severity == "error"]
    if bad:
        raise ValueError("답변이 글쓰기 기준에 맞지 않습니다: " + "; ".join(bad))
    a = AnswerEntry(question=question, question_norm=normalize_text(question), answer_text=answer_text.strip(),
                    topic=topic, article_id=article_id, field_answer_by=field_answer_by, event_id=event_id,
                    author=author, author_role=author_role, status="draft")
    db.add(a)
    db.commit()
    return a


def approve_answer(db: Session, src: ParticipantView, a: AnswerEntry, approver: str) -> dict:
    """FR-197 본부장 승인 → 같은 질문으로 '담당자 답변 필요'인 맞춤 초안을 다시 만든다 (FR-195)."""
    a.status, a.approved_by = "approved", approver
    db.commit()
    refreshed = 0
    for d in db.scalars(select(Draft).where(Draft.kind.in_(("custom", "answer")), Draft.status == "needs_answer")):
        ctx = src.get(d.participant_id, d.event_id)
        if ctx and normalize_text(ctx.pre_event_question or "") == a.question_norm and not d.edited_by:
            try:
                regenerate(db, src, d, f"{approver} (답변 승인)")
                refreshed += 1
            except ValueError as e:                       # 현장에서 이미 답한 질문 등 → 보내지 않고 사유를 남긴다
                d.status, d.reasons = "excluded", [str(e)]
                db.commit()
    from app.modules.content.service import resolve_answered
    resolved = resolve_answered(db, a.question_norm, a.article_id)        # 관심사 화면의 '담당자 답변 필요' 항목도 내린다
    return {"answer_id": a.id, "status": a.status, "refreshed_drafts": refreshed, "resolved_interests": resolved}
