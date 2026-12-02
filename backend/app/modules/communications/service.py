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
from app.modules.communications import schedule
from app.modules.communications.models import AnswerEntry, ContentDelivery, Draft, DraftRevision, MaterialsApproval
from app.modules.content.models import Article, InterestRecord
from app.modules.participants.b_view import ParticipantView

FROM = {"thank_you": "marketing@ieumlearning.example", "custom": "marketing@ieumlearning.example",
        "regular": "news@ieumlearning.example"}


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
def _find(db: Session, kind: str, email: str, event_id: Optional[str], issue: Optional[date]) -> Optional[Draft]:
    stmt = select(Draft).where(Draft.kind == kind, Draft.recipient_email == email)
    stmt = stmt.where(Draft.event_id == event_id) if event_id else stmt.where(Draft.issue_date == issue)
    return db.scalar(stmt)


def _save(db: Session, c: W.DraftContent, *, participant_id: Optional[str], email: str, event_id: Optional[str],
          issue: Optional[date], actor: str, action: str, existing: Optional[Draft] = None,
          scheduled_at: Optional[datetime] = None) -> Optional[Draft]:
    d = existing or _find(db, c.kind, email, event_id, issue)
    if d and d.sent_at and action == "generate":
        return d                                      # 이미 발송 처리된 초안은 다시 만들지 않는다 (FR-059 한 번만)
    if d and d.edited_by and action == "generate":
        if scheduled_at and not d.scheduled_send_at:
            d.scheduled_send_at = scheduled_at
        return None                                   # 담당자가 고친 초안은 자동 생성이 덮어쓰지 않는다
    if d and action == "generate" and (d.subject, d.body, d.status, list(d.article_ids or [])) == \
            (c.subject, c.body, c.status, c.article_ids):
        d.reasons, d.personalization, d.policy = c.reasons, c.personalization, c.policy
        if scheduled_at:
            d.scheduled_send_at = scheduled_at
        return d                                      # 내용이 같으면 버전·이력을 늘리지 않는다 (재실행 안전)
    if not d:
        d = Draft(kind=c.kind, participant_id=participant_id, recipient_email=email, event_id=event_id,
                  issue_date=issue, version=0)
        db.add(d)
    d.subject, d.body, d.status, d.reasons = c.subject, c.body, c.status, c.reasons
    d.article_ids, d.personalization, d.policy = c.article_ids, c.personalization, c.policy
    if scheduled_at:
        d.scheduled_send_at = scheduled_at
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
        raise ValueError("행사가 아직 종료되지 않아 감사 메일 초안을 만들 수 없습니다 (FR-057)")
    ev, companies, stats = src.event_info(event_id), src.companies(), Counter()
    ok, at = materials_approved(db, event_id), schedule.scheduled_send_at(row.event_date)
    for ctx in src.for_event(event_id):
        if ctx.attended is not True:                   # FR-058 참석자 전원
            continue
        c = W.write_thank_you(ev, src.recipient(ctx), src.sender_name, companies, materials_approved=ok)
        c.reasons += individual_reasons(ctx, c.policy)                    # 대표·임원 등은 한 통씩 확인 (정책 §6)
        d = _save(db, c, participant_id=ctx.participant_id, email=ctx.email, event_id=event_id, issue=None,
                  actor=actor, action=action, scheduled_at=at)
        stats["sent_kept" if d and d.sent_at else (d.status if d else "kept_manual")] += 1
    db.commit()
    return stats


# ---------------------------------------------------------------- 맞춤 연락
def _custom_content(db: Session, src: ParticipantView, ctx, rec: Optional[InterestRecord]) -> W.DraftContent:
    rec_d = (rec.recommendation if rec else {}) or {}
    art = db.get(Article, rec_d["article_id"]) if rec_d.get("article_id") else None
    ans = approved_answer(db, ctx.pre_event_question)
    approved = None
    if ans:
        approved = W.ApprovedAnswer(ans.answer_text, _ref(db.get(Article, ans.article_id)) if ans.article_id else None,
                                    ans.field_answer_by)
    return W.write_custom(src.event_info(ctx.event_id), src.recipient(ctx), question=ctx.pre_event_question,
                          topic=rec.primary_topic if rec else None, recommendation=_ref(art),
                          answer_status=rec_d.get("answer_status", "담당자 답변 필요"),
                          adoption_level=(rec.adoption or {}).get("level", "none") if rec else "none",
                          approved_answer=approved, sender_name=src.sender_name, other_companies=src.companies())


def generate_custom(db: Session, src: ParticipantView, event_id: str, actor: str) -> Counter:
    """FR-064 참석자별 맞춤 초안. 질문 있는 참석자 + 질문은 없지만 동의·관심 근거가 있는 참석자."""
    stats = Counter()
    for ctx in src.for_event(event_id):
        if ctx.attended is not True:
            continue
        rec = db.scalar(select(InterestRecord).where(InterestRecord.participant_id == ctx.participant_id,
                                                     InterestRecord.event_id == event_id))
        if not ctx.pre_event_question and not (rec and (rec.adoption or {}).get("level") in ("strong", "planning")):
            stats["skip_no_signal"] += 1               # 질문도 도입 신호도 없으면 감사 메일로 충분
            continue
        c = _custom_content(db, src, ctx, rec)
        d = _save(db, c, participant_id=ctx.participant_id, email=ctx.email, event_id=event_id, issue=None,
                  actor=actor, action="generate")
        stats[d.status if d else "kept_manual"] += 1
    db.commit()
    return stats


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


def generate_regular(db: Session, src: ParticipantView, issue: date, actor: str) -> Counter:
    """FR-076~084·203 격주 콘텐츠 레터. 회차 = 월요일, 직전 2주에 발행된 글만, 최대 3편, 이미 보낸 글 제외."""
    if issue.weekday() != 0:
        raise ValueError("정기 콘텐츠 회차는 월요일이어야 합니다 (FR-203)")
    start = issue - timedelta(days=14)
    window = list(db.scalars(select(Article).where(Article.status == "active", Article.published_at >= start,
                                                   Article.published_at < issue)
                             .order_by(Article.published_at.desc())))
    review_map = {k: v for k, v in src.meta.get("review_article_events", {}).items() if not k.startswith("_")}
    nxt, companies, stats = src.upcoming_event(issue), src.companies(), Counter()

    recipients: dict[str, tuple[Optional[object], W.Recipient]] = {}
    for ctx in src.consented_people():                 # 수신 동의 참가자 (이메일당 1명)
        recipients[ctx.email] = (ctx, src.recipient(ctx))
    for s in src.meta.get("newsletter_subscribers", []):   # 기존 구독자 (같은 이메일이면 1통, FR-079)
        email = s["email"].strip().lower()
        recipients.setdefault(email, (None, W.Recipient("", s.get("name", ""), None, "", email, True)))

    for email, (ctx, r) in recipients.items():
        sent = set(db.scalars(select(ContentDelivery.article_id).where(
            ContentDelivery.recipient_email == email,
            (ContentDelivery.issue_date.is_(None)) | (ContentDelivery.issue_date != issue))))
        attended = src.attended_events(ctx.participant_id) if ctx else set()
        pool = [a for a in window if a.article_id not in sent
                and (a.topic != "행사 후기" or review_map.get(a.article_id) in attended)]
        if ctx:
            rank = _topic_rank(db, ctx.participant_id)
            pool = [a for a in pool if a.topic in rank or a.topic == "행사 후기"]
            pool.sort(key=lambda a: (rank.index(a.topic) if a.topic in rank else 99, -a.published_at.toordinal()))
        c = W.write_regular(issue, r, [_ref(a) for a in pool], next_event=nxt, other_companies=companies)
        d = _save(db, c, participant_id=ctx.participant_id if ctx else None, email=email, event_id=None,
                  issue=issue, actor=actor, action="generate")
        stats[d.status if d else "kept_manual"] += 1
    db.commit()
    stats["window"] = f"{start} ~ {issue - timedelta(days=1)} 발행 {len(window)}편"  # type: ignore[assignment]
    return stats


# ---------------------------------------------------------------- 미리보기·수정·재생성
def _recipient_for(src: ParticipantView, d: Draft) -> W.Recipient:
    if d.participant_id and d.event_id:
        return src.recipient(src.get(d.participant_id, d.event_id))
    if d.participant_id:
        ctx = next(c for c in src.consented_people() if c.participant_id == d.participant_id)
        return src.recipient(ctx)
    return W.Recipient("", "", None, "", d.recipient_email, True)


def preview(db: Session, src: ParticipantView, d: Draft) -> dict:
    """FR-098 수신자·제목·본문·링크·발신 명의. 이 시점에만 이름·직함을 결합한다 (NFR-006)."""
    r = _recipient_for(src, d)
    sender = src.sender_name if d.kind != "regular" else "이음러닝"
    subject, body = W.render(d.subject, r, sender), W.render(d.body, r, sender)
    arts = [db.get(Article, a) for a in d.article_ids]
    return {
        "draft_id": d.id, "kind": d.kind, "status": d.status, "reasons": d.reasons, "version": d.version,
        "from": f"{W.SENDER_TITLE} {sender} <{FROM[d.kind]}>" if d.kind != "regular" else f"이음러닝 <{FROM[d.kind]}>",
        "to": f"{W.salutation(r)} <{d.recipient_email}>", "subject": subject, "body": body,
        "links": re.findall(r"https?://\S+", body),
        "articles": [{"article_id": a.article_id, "title": a.title, "url": a.url, "published_at": a.published_at.isoformat()}
                     for a in arts if a],
        "personalization": d.personalization, "policy": d.policy,
    }


def _recompute_status(src: ParticipantView, d: Draft, rep) -> None:
    reasons = []
    if NEEDS_ANSWER_MARK in d.body:
        d.status = "needs_answer"
        reasons.append("담당자 답변 필요 (FR-053·197)")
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
            reasons.append(f"{'·'.join(missing)} 링크가 비어 있어 승인할 수 없음 (FR-198)")
    d.reasons = reasons + individual_reasons(src.get(d.participant_id, d.event_id) if d.participant_id else None, d.policy)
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
    sender = src.sender_name if d.kind != "regular" else "이음러닝"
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
    _recompute_status(src, d, rep)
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
    elif d.kind == "custom":
        ctx = src.get(d.participant_id, d.event_id)
        rec = db.scalar(select(InterestRecord).where(InterestRecord.participant_id == d.participant_id,
                                                     InterestRecord.event_id == d.event_id))
        c = _custom_content(db, src, ctx, rec)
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
    for d in db.scalars(select(Draft).where(Draft.kind == "custom", Draft.status == "needs_answer")):
        ctx = src.get(d.participant_id, d.event_id)
        if ctx and normalize_text(ctx.pre_event_question or "") == a.question_norm and not d.edited_by:
            regenerate(db, src, d, f"{approver} (답변 승인)")
            refreshed += 1
    from app.modules.content.service import resolve_answered
    resolved = resolve_answered(db, a.question_norm, a.article_id)        # 관심사 화면의 '담당자 답변 필요' 항목도 내린다
    return {"answer_id": a.id, "status": a.status, "refreshed_drafts": refreshed, "resolved_interests": resolved}
