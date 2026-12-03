"""맞춤 연락 · 답변 메일 · 정기 콘텐츠 · 뉴스레터의 승인·가상 발송·현황 (메일 정책 v1.0 §1·§3.2~3.6·§6).

감사 메일(thank_you.py)과 같은 원칙: 승인된 초안만 나가고, 기한이 지나도 저절로 승인되지 않는다.
- 맞춤 연락·답변 메일: 행사 단위. 행사 후 영업일 3일째 09:00 목표, 7일을 넘기면 보내지 않고 담당자 확인.
- 정기 콘텐츠·뉴스레터: 회차(issue_date) 단위. 회차마다 문안 1번 승인, 직전 금요일 15:00까지 미승인이면 알림 대상.
실제 메일은 보내지 않는다 (NFR-013). 가상 발송은 sent_at 만 기록한다.
"""
from __future__ import annotations

import app.core.config  # noqa: F401

from collections import Counter
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.agents import draft_writer as W
from app.core.config import as_of
from app.modules.communications import schedule, service
from app.modules.communications.models import Draft
from app.modules.communications.thank_you import _stamp, delay_reason
from app.modules.participants.b_view import ParticipantView

KINDS = ("custom", "answer", "regular", "newsletter")
EXPIRED_NOTE = "행사 후 7일이 지나 보내지 않음 → 담당자 확인 필요"


def _check(kind: str, event_id: Optional[str], issue_date: Optional[date]) -> None:
    if kind not in KINDS:
        raise ValueError(f"지원하지 않는 메일 종류입니다: {kind}")
    if kind in ("custom", "answer") and not event_id:
        raise ValueError("맞춤 연락·답변 메일은 event_id 가 필요합니다")
    if kind in ("regular", "newsletter") and not issue_date:
        raise ValueError("정기 콘텐츠·뉴스레터는 issue_date 가 필요합니다")


def _drafts(db: Session, kind: str, event_id: Optional[str], issue_date: Optional[date],
            draft_ids: Optional[list[int]] = None):
    stmt = select(Draft).where(Draft.kind == kind)
    stmt = stmt.where(Draft.event_id == event_id) if kind in ("custom", "answer") else stmt.where(Draft.issue_date == issue_date)
    if draft_ids is not None:
        stmt = stmt.where(Draft.id.in_(draft_ids))
    return list(db.scalars(stmt.order_by(Draft.id)))


def _expired(d: Draft) -> bool:
    return bool(d.deadline_at and not d.sent_at and d.status != "excluded" and schedule.now() > d.deadline_at)


HELD_HOW = "보류 · 영업팀에 넘어감: 승인 현황에서 본부장이 '영업 중이지만 보내기'로 한 통씩 승인해야 합니다"


def held(db: Session, d: Draft) -> bool:
    """메일 정책 §3.2·§7: 영업팀에 넘어간 고객의 맞춤 연락·답변 메일은 보류. 승인 큐에서 풀어 승인한 것만 예외."""
    from app.workflows import approval as A                      # 승인 모듈이 이 모듈 묶음을 읽으므로 여기서 불러온다
    from app.workflows.models import APPROVED, ApprovalRequest
    if not A.sales_hold(db, d):
        return False
    req = db.get(ApprovalRequest, d.id)
    return not (req and req.stage == APPROVED and A.HOLD_RELEASE in (req.note or "") and not A.is_stale(req, d))


def approve_batch(db: Session, src: ParticipantView, kind: str, actor: str, *, event_id: Optional[str] = None,
                  issue_date: Optional[date] = None, draft_ids: Optional[list[int]] = None) -> dict:
    """문안을 한 번에 승인한다 (정기 콘텐츠·뉴스레터는 회차마다 1번). draft_ids 로 선택한 것만 승인할 수도 있다.
    대표·임원, 연락을 요청한 분, 검사 경고가 난 메일은 한 통씩 확인하도록 남기고, 준비 완료(ready)가 아닌 것은 승인하지 않는다."""
    _check(kind, event_id, issue_date)
    stats, individual = Counter(), []
    for d in _drafts(db, kind, event_id, issue_date, draft_ids):
        if d.status == "excluded" or d.sent_at:
            continue
        if d.status != "ready":
            stats["not_ready"] += 1
        elif _expired(d):
            stats["expired"] += 1
        elif d.approved_at:
            stats["already_approved"] += 1
        elif held(db, d):
            stats["held"] += 1
        elif service.individual_reasons(src.get(d.participant_id, d.event_id) if d.participant_id and d.event_id else None, d.policy):
            individual.append(d.id)
            stats["needs_individual"] += 1
        else:
            _stamp(d, actor, db)
            stats["approved"] += 1
    db.commit()
    return {"kind": kind, "event_id": event_id, "issue_date": issue_date.isoformat() if issue_date else None,
            **dict(stats), "individual_draft_ids": individual}


def _recheck(db: Session, src: ParticipantView, d: Draft) -> bool:
    """발송 직전 확인 (정책 §5): 이메일, 참석 여부, 수신 동의 상태가 승인 때와 같은가."""
    if not W.valid_email(d.recipient_email):
        return False
    if d.kind in ("custom", "answer"):
        ctx = src.get(d.participant_id, d.event_id)
        if ctx is None or ctx.attended is not True or ctx.email != d.recipient_email:
            return False
        return (ctx.marketing_consent is True) == (d.kind == "custom")        # 동의가 바뀌었으면 종류가 달라져야 함
    emails = {c.email.strip().lower() for c in src.consented_people()} | set(service._subscribers(src))
    return d.recipient_email.strip().lower() in emails


def virtual_send_batch(db: Session, src: ParticipantView, kind: str, actor: str, *, event_id: Optional[str] = None,
                       issue_date: Optional[date] = None, draft_ids: Optional[list[int]] = None) -> dict:
    """가상 발송: 승인된 초안 중 예정 시각이 된 것만. 승인 안 된 것·기한(7일) 지난 것·직전 확인에서 어긋난 것은 보내지 않는다."""
    _check(kind, event_id, issue_date)
    now_ts, stats = datetime.now(timezone.utc), Counter()
    for d in _drafts(db, kind, event_id, issue_date, draft_ids):
        if d.status == "excluded":
            continue
        if d.sent_at:
            stats["already_sent"] += 1
        elif d.status != "ready":
            stats["blocked"] += 1
        elif not d.approved_at:
            stats["not_approved"] += 1                       # 자동 승인 없음
        elif _expired(d):
            stats["expired"] += 1
            if not any(r.startswith("행사 후 7일이 지나 보내지 않음") for r in d.reasons or []):   # 예전 문구(번호 포함)와도 겹치지 않게 — C 한지원
                d.reasons = [*(d.reasons or []), EXPIRED_NOTE]
            d.approved_by = d.approved_at = None
        elif held(db, d):
            stats["held"] += 1                               # 승인 뒤에 영업팀에 넘어갔어도 보내지 않는다
        elif not schedule.is_due(d.scheduled_send_at):
            stats["not_due"] += 1
        elif not _recheck(db, src, d):
            stats["recheck_failed"] += 1
            d.reasons = [*(d.reasons or []), "발송 직전 확인에서 이메일·참석·수신 동의가 달라져 보내지 않음 → 담당자 확인 필요"]
            d.approved_by = d.approved_at = None
        else:
            d.sent_at = now_ts
            stats["sent"] += 1
    db.commit()
    return {"kind": kind, "virtual": True, "actor": actor, **dict(stats)}


def status(db: Session, src: ParticipantView, kind: str, *, event_id: Optional[str] = None,
           issue_date: Optional[date] = None) -> dict:
    """한 행사(또는 한 회차)의 승인·발송 현황과 일정 (알림 대상, 기한 초과, 승인 지연)."""
    _check(kind, event_id, issue_date)
    today = as_of()
    live = [d for d in _drafts(db, kind, event_id, issue_date) if d.status != "excluded"]
    unsent = [d for d in live if not d.sent_at]
    unapproved = [d for d in unsent if d.status == "ready" and not d.approved_at]
    delays = Counter(delay_reason(d, today) for d in live if delay_reason(d, today))
    expired = [d for d in unsent if _expired(d)]
    if kind in ("custom", "answer"):
        ev = src.events[event_id]
        at, dl = schedule.custom_target_at(ev.event_date), schedule.custom_deadline_at(ev.event_date)
        alert = schedule.custom_alert_at(at)
    else:
        at, dl, alert = schedule.regular_send_at(issue_date), None, schedule.regular_alert_at(issue_date)
    alert_due = bool(unapproved) and schedule.now() >= alert
    issues: list[str] = []
    if unapproved and alert_due:
        issues.append(f"{alert.strftime('%m.%d %H:%M')}까지 미승인 {len(unapproved)}건 → 매니저·본부장 알림 대상")
    if delays.get("승인 지연"):
        issues.append(f"예정 시점({at.strftime('%m.%d %H:%M')})이 지났는데 승인되지 않은 초안 {delays['승인 지연']}건")
    if delays.get("발송 지연"):
        issues.append(f"승인됐지만 예정 시점이 지나도 발송 처리되지 않은 초안 {delays['발송 지연']}건")
    if expired:
        issues.append(f"행사 후 7일이 지나 보내지 않는 초안 {len(expired)}건 → 담당자 확인")
    on_hold = sum(1 for d in unsent if held(db, d))
    if on_hold:
        issues.append(f"영업팀에 넘어간 고객 {on_hold}건 보류 → 보내려면 승인 현황에서 본부장이 한 통씩 승인")
    by_status = Counter(d.status for d in live)
    if by_status.get("blocked"):
        issues.append(f"연락처 오류·반복 연락 제한 등으로 승인할 수 없는 초안 {by_status['blocked']}건 → 담당자 확인")
    return {"kind": kind, "event_id": event_id, "issue_date": issue_date.isoformat() if issue_date else None,
            "drafts": len(live), "by_status": dict(by_status), "sent": len(live) - len(unsent), "unsent": len(unsent),
            "unapproved": len(unapproved), "delay": dict(delays), "expired": len(expired),
            "scheduled_send_at": at.isoformat(), "deadline_at": dl.isoformat() if dl else None,
            "approval_alert_at": alert.isoformat(), "approval_alert_due": alert_due, "issues": issues}
