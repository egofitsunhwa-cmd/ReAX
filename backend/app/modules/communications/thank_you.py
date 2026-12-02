"""감사 메일 운영 기능 (FR-059~063). 기준은 「메일 정책 v1.0」 §1·§3.1·§6·§8.

- 발표 자료 강사 승인(FR-060) · 문안 승인(행사마다 1번, 대표·임원 등은 한 통씩) · 가상 발송 · 누락 탐지 · 일정 초과 표시
- **승인된 초안만 발송 처리된다. 기한이 지나도 저절로 승인되지 않는다** (정책 §1-1).
- 실제 메일은 보내지 않는다 (NFR-013). '가상 발송'은 발송 처리 시각(sent_at)만 기록한다.
- 승인 위임(본부장이 맡긴 동안 매니저), 알림 발송, 승인 큐 화면은 C의 workflow 가 이어받는다. 여기서는 판단에 필요한 상태와 알림 대상 표시까지 한다.
"""
from __future__ import annotations

import app.core.config  # noqa: F401

from collections import Counter
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.agents import draft_writer as W
from app.core.config import as_of
from app.modules.communications import schedule, service
from app.modules.communications.models import Draft, MaterialsApproval
from app.modules.participants.b_view import ParticipantView

MATERIALS_NOTE = "발표 자료 승인 상태가 바뀌었는데 담당자가 고친 초안이라 자동으로 바꾸지 않음 → 자료 문단 확인 필요"


# ---------------------------------------------------------------- FR-060 발표 자료 (강사 승인)
def set_materials_approval(db: Session, src: ParticipantView, event_id: str, approved: bool, actor: str,
                           note: Optional[str] = None) -> dict:
    """강사의 발표 자료 공유 승인을 기록하고 이미 만든 감사 메일 초안에 반영한다 (발송된 초안은 그대로).
    승인 여부가 바뀌면 문안이 바뀌므로 해당 초안의 메일 승인은 풀리고 다시 받아야 한다 (정책 §6)."""
    if event_id not in src.events:
        raise LookupError(f"등록되지 않은 행사입니다: {event_id}")
    row = db.get(MaterialsApproval, event_id)
    changed = row is None or row.approved != approved
    row = row or MaterialsApproval(event_id=event_id)
    row.approved, row.approved_by, row.note = approved, actor, note
    db.add(row)
    db.commit()
    out = {"event_id": event_id, "approved": approved, "approved_by": actor, "note": note, "drafts": {}}
    ev = src.events[event_id]
    if changed and schedule.event_ended(ev.event_date, ev.ended_at, as_of()):
        out["drafts"] = dict(service.generate_thank_you(db, src, event_id, actor))
        # 담당자가 고친 초안은 자동으로 바꾸지 않으므로 승인 상태와 어긋날 수 있음을 초안에 남긴다 (담당자 확인 필요)
        for d in db.scalars(select(Draft).where(Draft.kind == "thank_you", Draft.event_id == event_id,
                                                Draft.edited_by.is_not(None), Draft.sent_at.is_(None))):
            if MATERIALS_NOTE not in (d.reasons or []):
                d.reasons = [*(d.reasons or []), MATERIALS_NOTE]
            d.approved_by = d.approved_at = None
        db.commit()
    return out


def get_materials_approval(db: Session, event_id: str) -> dict:
    row = db.get(MaterialsApproval, event_id)
    return {"event_id": event_id, "approved": bool(row and row.approved), "approved_by": row.approved_by if row else None,
            "note": row.note if row else None, "updated_at": row.updated_at.isoformat() if row else None}


# ---------------------------------------------------------------- 메일 승인 (정책 §6)
def _stamp(d: Draft, actor: str) -> None:
    d.approved_by, d.approved_at = actor, datetime.now(timezone.utc)


def approve_event(db: Session, src: ParticipantView, event_id: str, actor: str) -> dict:
    """행사의 감사 메일 문안을 한 번에 승인한다 (정책 §3.1 '행사마다 문안 1번').
    대표·임원, 설문에서 연락을 요청한 분, 검사 경고가 난 메일은 여기서 승인하지 않고 한 통씩 확인하도록 남긴다 (§6).
    준비 완료(ready)가 아닌 초안(막힘·제외)은 승인하지 않는다."""
    if event_id not in src.events:
        raise LookupError(f"등록되지 않은 행사입니다: {event_id}")
    stats, individual = Counter(), []
    for d in db.scalars(select(Draft).where(Draft.kind == "thank_you", Draft.event_id == event_id)):
        if d.status == "excluded" or d.sent_at:
            continue
        if d.status != "ready":
            stats["not_ready"] += 1
        elif d.approved_at:
            stats["already_approved"] += 1
        elif service.individual_reasons(src.get(d.participant_id, d.event_id), d.policy):
            individual.append(d.id)
            stats["needs_individual"] += 1
        else:
            _stamp(d, actor)
            stats["approved"] += 1
    db.commit()
    return {"event_id": event_id, **dict(stats), "individual_draft_ids": individual}


def approve_draft(db: Session, d: Draft, actor: str) -> Draft:
    """한 통씩 승인. 준비 완료(ready) 초안만 승인할 수 있다 (링크 누락·연락처 오류·답변 필요는 먼저 해결)."""
    if d.sent_at:
        raise ValueError("이미 발송 처리된 초안입니다")
    if d.status != "ready":
        raise ValueError(f"'{d.status}' 상태의 초안은 승인할 수 없습니다. 사유를 먼저 해결해 주세요: " + "; ".join(d.reasons or []))
    _stamp(d, actor)
    db.commit()
    return d


# ---------------------------------------------------------------- FR-062·063 누락 탐지 · 일정 초과
def delay_reason(d: Draft, today) -> Optional[str]:
    """예정 시점이 지났는데 발송 처리되지 않은 초안의 이유: 승인이 안 됨(승인 지연) / 승인됐는데 발송 전(발송 지연)."""
    if not schedule.is_overdue(d.scheduled_send_at, d.sent_at, d.status, today):
        return None
    return "발송 지연" if d.approved_at else "승인 지연"


def monitor(db: Session, src: ParticipantView, event_id: Optional[str] = None, only_issues: bool = False) -> list[dict]:
    """행사별 감사 메일 현황. 종료됐는데 초안이 없거나 일부 빠진 행사(FR-062), 예정 시점이 지난 초안(FR-063),
    발송 시각 30분 전(08:30)까지 승인되지 않은 초안(알림 대상, 정책 §3.1)을 찾는다."""
    today, out = as_of(), []
    for ev_id, ev in sorted(src.events.items()):
        if event_id and ev_id != event_id:
            continue
        attendees = {r.participant_id for r in src.for_event(ev_id) if r.attended is True}
        ended = schedule.event_ended(ev.event_date, ev.ended_at, today)
        live = [d for d in db.scalars(select(Draft).where(Draft.kind == "thank_you", Draft.event_id == ev_id))
                if d.status != "excluded"]
        missing = sorted(attendees - {d.participant_id for d in live})
        by_status = Counter(d.status for d in live)
        unsent = [d for d in live if not d.sent_at]
        unapproved = [d for d in unsent if d.status == "ready" and not d.approved_at]
        overdue = [d for d in live if delay_reason(d, today)]
        reasons = Counter(delay_reason(d, today) for d in overdue)
        at = schedule.scheduled_send_at(ev.event_date)
        alert_at = schedule.approval_alert_at(at)
        alert_due = bool(unapproved) and today >= at.astimezone(schedule.TZ).date()
        materials_ok = service.materials_approved(db, ev_id)

        if not ended:
            state = "종료 전"
        elif not attendees:
            state = "참석자 없음"
        elif not live:
            state = "미생성"
        elif missing:
            state = "일부 누락"
        elif reasons.get("승인 지연"):
            state = "승인 지연"
        elif reasons.get("발송 지연"):
            state = "발송 지연"
        elif unapproved:
            state = "승인 대기"
        elif unsent:
            state = "발송 대기"
        else:
            state = "발송 완료"

        issues: list[str] = []
        if ended and attendees:
            if state == "미생성":
                issues.append(f"참석자 {len(attendees)}명의 감사 메일 초안이 아직 없음 (FR-062)")
            elif missing:
                issues.append(f"참석자 {len(attendees)}명 중 {len(missing)}명의 감사 메일 초안이 없음 (FR-062)")
            if reasons.get("승인 지연"):
                issues.append(f"예정 시점({at.strftime('%m.%d %H:%M')})이 지났는데 승인되지 않은 초안 {reasons['승인 지연']}건 → 승인 지연 (FR-063, 정책 §6)")
            if reasons.get("발송 지연"):
                issues.append(f"승인됐지만 예정 시점({at.strftime('%m.%d %H:%M')})이 지나도 발송 처리되지 않은 초안 {reasons['발송 지연']}건 (FR-063)")
            if alert_due and not reasons.get("승인 지연"):
                issues.append(f"{alert_at.strftime('%m.%d %H:%M')}까지 미승인 초안 {len(unapproved)}건 → 매니저·본부장 알림 대상 (정책 §3.1)")
            if by_status.get("blocked"):
                issues.append(f"링크 누락·연락처 오류 등으로 승인할 수 없는 초안 {by_status['blocked']}건 → 담당자 확인 필요")
            if not materials_ok:
                issues.append("발표 자료: 강사 승인 전이라 자료 없이 보내도록 되어 있음 (FR-060, 정책 §3.1)")
        out.append({
            "event_id": ev_id, "name": ev.name, "event_date": ev.event_date.isoformat(), "ended": ended, "state": state,
            "scheduled_send_at": at.isoformat(), "approval_alert_at": alert_at.isoformat(), "approval_alert_due": alert_due,
            "attendees": len(attendees), "drafts": len(live), "by_status": dict(by_status), "sent": len(live) - len(unsent),
            "unsent": len(unsent), "unapproved": len(unapproved), "overdue": len(overdue), "delay": dict(reasons),
            "overdue_days": schedule.overdue_days(at, today) if overdue else 0,
            "missing": len(missing), "missing_participants": missing[:50], "materials_approved": materials_ok, "issues": issues,
        })
    return [r for r in out if r["issues"]] if only_issues else out


# ---------------------------------------------------------------- 가상 발송
def virtual_send(db: Session, src: ParticipantView, event_id: str, actor: str) -> dict:
    """가상 발송: **승인된** 초안 중 예정일이 된 것에 발송 처리 시각을 기록한다. 실제 메일은 보내지 않는다 (NFR-013).
    사람당 한 통(FR-059). 발송 직전에 참석 여부와 이메일을 다시 확인하고, 어긋나면 보내지 않고 건수로 알린다 (정책 §5).
    승인되지 않은 초안은 기한이 지나도 보내지 않는다 (정책 §1-1)."""
    today, now_ts, stats = as_of(), datetime.now(timezone.utc), Counter()
    for d in db.scalars(select(Draft).where(Draft.kind == "thank_you", Draft.event_id == event_id)):
        if d.status == "excluded":
            continue
        if d.sent_at:
            stats["already_sent"] += 1
        elif d.status != "ready":
            stats["blocked"] += 1
        elif not d.approved_at:
            stats["not_approved"] += 1                     # 자동 승인 없음
        elif d.scheduled_send_at and d.scheduled_send_at.astimezone(schedule.TZ).date() > today:
            stats["not_due"] += 1
        else:
            ctx = src.get(d.participant_id, d.event_id)
            if ctx is None or ctx.attended is not True or not W.valid_email(d.recipient_email) or ctx.email != d.recipient_email:
                stats["recheck_failed"] += 1               # 발송 직전 확인: 참석 여부·이메일이 바뀜 → 담당자 확인
                d.reasons = [*(d.reasons or []), "발송 직전 확인에서 참석 여부 또는 이메일이 달라져 보내지 않음 → 담당자 확인 필요"]
                d.approved_by = d.approved_at = None
            else:
                d.sent_at = now_ts
                stats["sent"] += 1
    db.commit()
    return {"event_id": event_id, "virtual": True, "actor": actor, **dict(stats)}
