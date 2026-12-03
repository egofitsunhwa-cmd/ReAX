"""감사 메일 운영 기능 (FR-059~063). 기준은 「메일 정책 v1.0」 §1·§3.1·§6·§8.

- 발표 자료 강사 승인(FR-060) · 문안 승인(행사마다 1번, 대표·임원 등은 한 통씩) · 가상 발송 · 누락 탐지 · 일정 초과 표시
- **승인된 초안만 발송 처리된다. 기한이 지나도 저절로 승인되지 않는다** (정책 §1-1).
- 실제 메일은 보내지 않는다 (NFR-013). '가상 발송'은 발송 처리 시각(sent_at)만 기록한다.
- 승인 위임(본부장이 맡긴 동안 매니저), 알림 발송, 승인 큐 화면은 C의 workflow 가 이어받는다. 여기서는 판단에 필요한 상태와 알림 대상 표시까지 한다.
"""
from __future__ import annotations

import app.core.config  # noqa: F401

import logging
from collections import Counter
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.agents import draft_writer as W
from app.core.config import as_of
from app.modules.communications import history, schedule, service
from app.modules.communications.models import Draft, MaterialsApproval, ThankYouAutoSend
from app.modules.participants.b_view import ParticipantView

log = logging.getLogger(__name__)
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
def _stamp(d: Draft, actor: str, db: Optional[Session] = None) -> None:
    """승인 기록. 메일 초안 화면의 승인도 승인 큐의 승인 이력(FR-120)에 남긴다."""
    d.approved_by, d.approved_at = actor, datetime.now(timezone.utc)
    if db is not None:
        from app.workflows.models import APPROVED, ApprovalLog
        db.add(ApprovalLog(draft_id=d.id, action="approve", from_stage=None, to_stage=APPROVED, actor=actor,
                           actor_role="head", draft_version=d.version, note="메일 초안 화면에서 승인"))


def approve_event(db: Session, src: ParticipantView, event_id: str, actor: str, draft_ids: Optional[list[int]] = None) -> dict:
    """행사의 감사 메일 문안을 한 번에 승인한다 (정책 §3.1 '행사마다 문안 1번'). draft_ids 를 주면 선택한 초안만 승인한다 (일괄 선택).
    대표·임원, 설문에서 연락을 요청한 분, 검사 경고가 난 메일은 여기서 승인하지 않고 한 통씩 확인하도록 남긴다 (§6).
    준비 완료(ready)가 아닌 초안(막힘·제외)은 승인하지 않는다."""
    if event_id not in src.events:
        raise LookupError(f"등록되지 않은 행사입니다: {event_id}")
    stats, individual = Counter(), []
    stmt = select(Draft).where(Draft.kind == "thank_you", Draft.event_id == event_id)
    if draft_ids is not None:
        mine = {d.id for d in db.scalars(stmt)}
        stats["ignored"] = len([i for i in set(draft_ids) if i not in mine])          # 다른 행사·다른 종류의 초안은 건드리지 않는다
        stmt = stmt.where(Draft.id.in_(draft_ids))
    for d in db.scalars(stmt):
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
            _stamp(d, actor, db)
            stats["approved"] += 1
    db.commit()
    return {"event_id": event_id, **dict(stats), "individual_draft_ids": individual}


def approve_draft(db: Session, d: Draft, actor: str) -> Draft:
    """한 통씩 승인. 준비 완료(ready) 초안만 승인할 수 있다 (링크 누락·연락처 오류·답변 필요는 먼저 해결)."""
    if d.sent_at:
        raise ValueError("이미 발송 처리된 초안입니다")
    if d.status != "ready":
        raise ValueError(f"'{d.status}' 상태의 초안은 승인할 수 없습니다. 사유를 먼저 해결해 주세요: " + "; ".join(d.reasons or []))
    from app.modules.communications import batch                 # batch 가 이 모듈을 읽으므로 여기서 불러온다
    if batch.held(db, d):
        raise ValueError(batch.HELD_HOW)
    _stamp(d, actor, db)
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

        past = history.past_sent_on(db, ev_id)
        if past:
            missing, unsent, unapproved, overdue, reasons, alert_due = [], [], [], [], Counter(), False
            state = "과거 발송"
        elif not ended:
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
        if ended and attendees and not past:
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
            "auto_send": get_auto_send(db, ev_id),
            "past_sent_on": past.isoformat() if past else None,
        })
    return [r for r in out if r["issues"]] if only_issues else out


# ---------------------------------------------------------------- 대시보드: 후속 연락 완료율(감사 메일 발송률)
def send_summary(db: Session, src: ParticipantView) -> dict:
    """행사별 감사 메일 건수와 발송률·미발송률 (후속 연락 = 감사 메일).

    - 대상: 발송 예정 시각(행사 다음 날 09:00)이 지난 행사의 참석자 전원. 발송 제외(excluded) 처리된 사람은 대상에서 뺀다.
    - 발송: 가상 발송이 끝난 사람. 미발송 = 대상 - 발송 (승인 전·막힘·초안 없음 모두 포함).
    - 지연: 미발송 초안 중 예정 시점이 지난 것. 누락: 대상인데 초안이 없는 사람.
    - 예정 시각 전인 행사는 표에는 보이지만 합계·비율에는 넣지 않는다.
    """
    today, events = as_of(), []
    total = Counter()
    for ev_id, ev in sorted(src.events.items()):
        attendees = {r.participant_id for r in src.for_event(ev_id) if r.attended is True}
        at = schedule.scheduled_send_at(ev.event_date)
        ended = schedule.event_ended(ev.event_date, ev.ended_at, today)
        due = ended and at <= schedule.now()
        mine: dict[str, list[Draft]] = {}              # 사람 기준으로 묶는다 (한 사람에게 초안이 둘이어도 한 번만 센다)
        for d in db.scalars(select(Draft).where(Draft.kind == "thank_you", Draft.event_id == ev_id)):
            if d.participant_id in attendees:
                mine.setdefault(d.participant_id, []).append(d)
        done = {pid for pid, ds in mine.items() if any(d.sent_at for d in ds)}
        excluded = {pid for pid, ds in mine.items() if pid not in done and all(d.status == "excluded" for d in ds)}
        past = history.past_sent_on(db, ev_id)
        if past:                                       # 원본 행사 목록의 발송 기록: 그 행사 참석자 전원에게 보낸 것으로 센다
            target, excluded, due = set(attendees), set(), True
            sent, missing, delayed = len(target), 0, 0
        else:
            target = attendees - excluded
            sent = len(target & done)
            missing = sum(1 for pid in target if pid not in mine)
            delayed = sum(1 for pid in target - done if any(delay_reason(d, today) for d in mine.get(pid, [])))
        row = {"event_id": ev_id, "name": ev.name, "event_date": ev.event_date.isoformat(), "due": due,
               "scheduled_send_at": at.isoformat(), "target": len(target), "sent": sent, "unsent": len(target) - sent,
               "delayed": delayed, "missing": missing, "excluded": len(excluded),
               "past_sent_on": past.isoformat() if past else None,
               "past_lag_days": (past - ev.event_date).days if past else None}
        events.append(row)
        if due:
            total.update({k: row[k] for k in ("target", "sent", "unsent", "delayed", "missing")})
            total["past_sent"] += row["sent"] if past else 0
    t = total["target"]
    sent_rate = round(total["sent"] * 100 / t) if t else None
    return {"as_of": today.isoformat(), "events": events,
            "total": {**{k: total[k] for k in ("target", "sent", "unsent", "delayed", "missing", "past_sent")},
                      "sent_rate": sent_rate, "unsent_rate": None if sent_rate is None else 100 - sent_rate}}


# ---------------------------------------------------------------- 가상 발송
def virtual_send(db: Session, src: ParticipantView, event_id: str, actor: str, draft_ids: Optional[list[int]] = None) -> dict:
    """가상 발송: **승인된** 초안 중 예정일이 된 것에 발송 처리 시각을 기록한다. 실제 메일은 보내지 않는다 (NFR-013).
    사람당 한 통(FR-059). 발송 직전에 참석 여부와 이메일을 다시 확인하고, 어긋나면 보내지 않고 건수로 알린다 (정책 §5).
    승인되지 않은 초안은 기한이 지나도 보내지 않는다 (정책 §1-1)."""
    now_ts, stats = datetime.now(timezone.utc), Counter()
    stmt = select(Draft).where(Draft.kind == "thank_you", Draft.event_id == event_id)
    if draft_ids is not None:                              # 목록에서 선택한 초안만 (일괄 선택 발송)
        stmt = stmt.where(Draft.id.in_(draft_ids))
    for d in db.scalars(stmt):
        if d.status == "excluded":
            continue
        if not d.sent_at and history.past_sent_on(db, event_id):
            stats["past_sent"] += 1                        # 과거에 이미 보낸 행사 (다시 보내지 않음)
            continue
        if d.sent_at:
            stats["already_sent"] += 1
        elif d.status != "ready":
            stats["blocked"] += 1
        elif not d.approved_at:
            stats["not_approved"] += 1                     # 자동 승인 없음
        elif not schedule.is_due(d.scheduled_send_at):     # 예정 시각(예: 09:00)이 되기 전에는 보내지 않는다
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


# ---------------------------------------------------------------- 예약 자동 발송
def get_auto_send(db: Session, event_id: str) -> dict:
    row = db.get(ThankYouAutoSend, event_id)
    return {"event_id": event_id, "enabled": bool(row and row.enabled), "updated_by": row.updated_by if row else None,
            "last_run_at": row.last_run_at.isoformat() if row and row.last_run_at else None,
            "last_result": row.last_result if row else None}


def set_auto_send(db: Session, src: ParticipantView, event_id: str, enabled: bool, actor: str) -> dict:
    """행사별 예약 자동 발송 켜기·끄기. 켜도 승인되지 않은 초안은 나가지 않는다 (정책 §1)."""
    if event_id not in src.events:
        raise LookupError(f"등록되지 않은 행사입니다: {event_id}")
    row = db.get(ThankYouAutoSend, event_id) or ThankYouAutoSend(event_id=event_id)
    row.enabled, row.updated_by = enabled, actor
    db.add(row)
    db.commit()
    return get_auto_send(db, event_id)


def run_auto_send(db: Session, src: ParticipantView) -> list[dict]:
    """자동 발송이 켜진 행사마다 '승인된 초안 중 예정 시각이 지난 것'을 가상 발송하고 결과를 기록한다.
    승인하지 않고, 승인 안 된 초안은 그대로 두어 승인 지연으로 남는다."""
    out = []
    for row in db.scalars(select(ThankYouAutoSend).where(ThankYouAutoSend.enabled.is_(True))):
        if row.event_id not in src.events:
            continue
        result = virtual_send(db, src, row.event_id, "auto")
        result.pop("actor", None)
        row.last_run_at, row.last_result = datetime.now(timezone.utc), result
        db.commit()
        out.append(result)
    return out


def auto_send_tick(engine) -> int:
    """서버의 정기 실행(스케줄러)이 부르는 한 번의 점검. 실패해도 서버는 계속 돌고, 다음 점검에서 다시 시도한다."""
    from sqlalchemy.orm import Session as _S
    try:
        with _S(engine) as db:
            src = ParticipantView(db.connection())
            return sum(r.get("sent", 0) for r in run_auto_send(db, src))
    except Exception as e:  # noqa: BLE001
        log.warning("예약 자동 발송 점검 실패: %s", type(e).__name__)
        return 0
