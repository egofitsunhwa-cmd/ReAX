"""발송 일정 · 가상 발송 · 발송 상태 · 승인 지연 알림 (FR-121·122·123·125). C 파트, 화면 H-09.

김선화(B) 코드가 이미 정한 것을 그대로 쓴다:
- 종류별 예정 시각·최대 기한 (schedule.py, data/reference/send_schedule.json) → 초안의 scheduled_send_at·deadline_at
- 승인 지연 / 발송 지연 판단 (thank_you.delay_reason)
여기서 더하는 것:
- FR-121 모든 메일 종류를 한 일정표로 (날짜별·행사/회차별 묶음)
- FR-122 '시뮬레이션 실행': 예정 시각이 된 **승인된** 메일만 가상 발송. 본부장·운영 매니저 모두.
  승인 큐 규칙(승인 뒤 문안이 바뀌면 다시 승인 · 영업 진행 중 보류)과 발송 직전 재검증(FR-108)을 모두 거친다. 실제 메일은 보내지 않는다 (NFR-013).
- FR-123 상태 하나로 계산: 답변 필요 → 초안 → 승인 대기 → (반려) → 발송 대기 → 가상 발송 완료 / 보류 / 제외.
  지연·막힘은 상태가 아니라 칩 (D-1 · 오늘 · 승인 지연 · 발송 지연 · 기한 지남 · 발송 막힘: 이유).
  보내기 직전에 막히면 상태는 '발송 대기' 그대로 두고 '발송 막힘: 이유' 칩을 붙인다 (승인을 지우지 않는다).
- FR-125 승인 지연 알림: 기한(예정 발송 시각) 하루 전 1번, 기한이 지나면 1번 → 메일 하나당 최대 2번.
  같은 날 생긴 알림은 본부장·운영 매니저 앞으로 한 통(가상)으로 묶는다. 처리 결과(승인됨/반려됨/아직 대기)를 따라간다.
"""
from __future__ import annotations

import app.core.config  # noqa: F401

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.agents import draft_writer as W
from app.core.config import as_of
from app.modules.communications import schedule, service, thank_you
from app.modules.communications.models import Draft
from app.modules.participants.b_view import ParticipantView
from app.modules.sales.models import SalesHandoff
from app.workflows import approval as A
from app.workflows.screen_text import clean
from app.workflows.models import (APPROVED, PENDING, REJECTED, SENT, AlertMail, ApprovalAlert, ApprovalLog,
                                  ApprovalRequest)

SEND_ROLES = ("head", "ops")
STATES = ["답변 필요", "초안", "승인 대기", "반려", "발송 대기", "가상 발송 완료", "보류", "제외"]
WEEKDAY = "월화수목금토일"
ALERT_STAGE_LABEL = {"d1": "D-1", "overdue": "기한 지남"}
ALERT_RECIPIENTS = ["head", "ops"]          # 본부장 · 운영 매니저 (FR-125)


def _local(dt: Optional[datetime]) -> Optional[datetime]:
    return dt.astimezone(schedule.TZ) if dt else None


def expired(d: Draft) -> bool:
    """FR-070 최대 기한(행사 후 7일)이 지나 보내지 않는 메일."""
    return bool(d.deadline_at and not d.sent_at and d.status != "excluded" and schedule.now() > d.deadline_at)


class Snapshot:
    """한 번에 읽어 두는 승인·영업 인계·기록 (메일마다 질의하지 않게)."""

    def __init__(self, db: Session, src: ParticipantView):
        self.db, self.src = db, src
        self.reqs = {r.draft_id: r for r in db.scalars(select(ApprovalRequest))}
        # 영업 보류는 사람 × 그 행사 (A.sales_hold 와 같은 기준)
        self.handed = {(str(p), str(e)) for p, e in db.execute(select(SalesHandoff.participant_id, SalesHandoff.event_id))}
        self.last: dict[int, ApprovalLog] = {}
        for x in db.scalars(select(ApprovalLog).where(ApprovalLog.action.in_(("approve", "cancel", "send", "send_blocked")))
                            .order_by(ApprovalLog.id)):
            self.last[x.draft_id] = x
        self.alerts: dict[int, set[str]] = defaultdict(set)
        for a in db.scalars(select(ApprovalAlert)):
            self.alerts[a.draft_id].add(a.stage)
        self._consented: Optional[set[str]] = None

    def held(self, d: Draft) -> bool:
        if d.kind not in ("custom", "answer") or not d.participant_id or not d.event_id \
                or (str(d.participant_id), str(d.event_id)) not in self.handed:
            return False
        req = self.reqs.get(d.id)
        released = bool(req and req.stage == APPROVED and A.HOLD_RELEASE in (req.note or "") and not A.is_stale(req, d))
        return not released

    def block_reason(self, d: Draft) -> Optional[str]:
        x = self.last.get(d.id)
        return clean(x.note) if x and x.action == "send_blocked" else None

    def consented(self) -> set[str]:
        if self._consented is None:
            self._consented = ({c.email.strip().lower() for c in self.src.consented_people() if c.email}
                               | set(service._subscribers(self.src)))
        return self._consented


# ================================================================ FR-123 상태
def state(d: Draft, snap: Snapshot) -> str:
    if d.status == "excluded":
        return "제외"
    if d.sent_at:
        return "가상 발송 완료"
    req = snap.reqs.get(d.id)
    live = req is not None and not A.is_stale(req, d)
    if live and req.stage == APPROVED:
        base = "발송 대기"
    elif req is None and d.approved_at:
        base = "발송 대기"                              # B 화면에서 바로 승인한 메일 (승인 요청 없이)
    elif live and req.stage == PENDING:
        base = "승인 대기"
    elif req is not None and req.stage == REJECTED and req.draft_version == d.version:
        base = "반려"
    elif d.status == "needs_answer":
        base = "답변 필요"
    else:
        base = "초안"
    if base in ("초안", "승인 대기", "발송 대기") and snap.held(d):
        return "보류"
    return base


def chips(d: Draft, snap: Snapshot, today: date) -> list[str]:
    out: list[str] = []
    if d.sent_at or d.status == "excluded":
        return out
    at = _local(d.scheduled_send_at)
    if at:
        left = (at.date() - today).days
        if left == 1:
            out.append("D-1")
        elif left == 0:
            out.append("오늘")
    delay = thank_you.delay_reason(d, today)
    if delay:
        out.append(delay)
    if expired(d):
        out.append("기한 지남 (행사 후 7일)")
    block = snap.block_reason(d)
    if block:
        out.append("발송 막힘: " + block)
    if d.status == "blocked":
        out.append("승인 불가: " + clean((d.reasons or ["확인 필요"])[0]))
    return out


def _title(d: Draft, src: ParticipantView) -> str:
    if d.event_id:
        ev = src.events.get(d.event_id)
        return ev.name if ev else d.event_id
    return f"{d.issue_date:%m.%d} 회차" if d.issue_date else "정기"


def item(d: Draft, snap: Snapshot, today: date) -> dict:
    src = snap.src
    ctx = src.get(d.participant_id, d.event_id) if d.participant_id and d.event_id else None
    at, dl = _local(d.scheduled_send_at), _local(d.deadline_at)
    return {
        "draft_id": d.id, "kind": d.kind, "kind_label": A.KIND_LABEL.get(d.kind, d.kind),
        "event_id": d.event_id, "title": _title(d, src), "issue_date": d.issue_date.isoformat() if d.issue_date else None,
        "subject": d.subject,
        "recipient": {"name": ctx.name if ctx else None, "company": ctx.company if ctx else None, "email": d.recipient_email},
        "scheduled_send_at": at.isoformat() if at else None, "deadline_at": dl.isoformat() if dl else None,
        "state": state(d, snap), "chips": chips(d, snap, today),
        "approved_by": d.approved_by, "sent_at": _local(d.sent_at).isoformat() if d.sent_at else None,
    }


# ================================================================ FR-121 발송 일정
def _drafts_between(db: Session, start: date, end: date) -> list[Draft]:
    lo = datetime.combine(start, time.min, tzinfo=schedule.TZ)
    hi = datetime.combine(end, time.min, tzinfo=schedule.TZ)
    return list(db.scalars(select(Draft).where(Draft.scheduled_send_at >= lo, Draft.scheduled_send_at < hi,
                                               Draft.status != "excluded").order_by(Draft.scheduled_send_at, Draft.id)))


def calendar(db: Session, src: ParticipantView, start: Optional[date] = None, days: int = 7) -> dict:
    """주간 발송 일정: 날짜 → (메일 종류 · 행사/회차) 묶음마다 예정 시각, 통수, 상태별 수, 칩 수."""
    today = as_of()
    start = start or (today - timedelta(days=today.weekday()))              # 기본: 이번 주 월요일
    days = max(1, min(days, 31))
    snap = Snapshot(db, src)
    by_day: dict[date, dict[tuple, dict]] = defaultdict(dict)
    totals = Counter()
    for d in _drafts_between(db, start, start + timedelta(days=days)):
        at = _local(d.scheduled_send_at)
        key = (d.kind, d.event_id or "", d.issue_date)
        g = by_day[at.date()].setdefault(key, {
            "kind": d.kind, "kind_label": A.KIND_LABEL.get(d.kind, d.kind), "event_id": d.event_id,
            "issue_date": d.issue_date.isoformat() if d.issue_date else None, "title": _title(d, src),
            "time": at.strftime("%H:%M"), "count": 0, "states": Counter(), "chips": Counter()})
        st = state(d, snap)
        g["count"] += 1
        g["states"][st] += 1
        for c in chips(d, snap, today):
            g["chips"][c.split(":")[0]] += 1
        totals[st] += 1
    out_days = []
    for i in range(days):
        day = start + timedelta(days=i)
        groups = sorted(by_day.get(day, {}).values(), key=lambda g: (g["time"], g["kind"], g["title"]))
        out_days.append({"date": day.isoformat(), "weekday": WEEKDAY[day.weekday()], "is_today": day == today,
                         "business_day": schedule.is_business_day(day),
                         "groups": [{**g, "states": dict(g["states"]), "chips": dict(g["chips"])} for g in groups]})
    return {"as_of": today.isoformat(), "start": start.isoformat(), "days": out_days,
            "totals": {s: totals.get(s, 0) for s in STATES}, "simulation": simulation_summary(db, snap)}


def simulation_summary(db: Session, snap: Snapshot) -> dict:
    """H-09 ② 시뮬레이션 칸: 지금 실행하면 실제로 나갈 메일 수(예정 시각이 된 승인 메일 중 막힘 없는 것),
    막힐 메일 수, 지금까지 가상 발송한 수, 실제 발송 0."""
    due = blocked = 0
    for d in db.scalars(select(Draft).where(Draft.sent_at.is_(None), Draft.status != "excluded")):
        if _approved(d, snap) and schedule.is_due(d.scheduled_send_at):
            if why_not_send(db, snap, d):
                blocked += 1
            else:
                due += 1
    sent = len(list(db.scalars(select(Draft.id).where(Draft.sent_at.is_not(None)))))
    logs = len(list(db.scalars(select(ApprovalLog.id).where(ApprovalLog.action == "send"))))
    return {"due_approved": due, "due_blocked": blocked, "sent_total": sent, "send_logs": logs, "real_sent": 0}


def items(db: Session, src: ParticipantView, *, day: Optional[date] = None, kind: Optional[str] = None,
          event_id: Optional[str] = None, issue_date: Optional[date] = None, state_filter: Optional[str] = None) -> list[dict]:
    """FR-123 메일별 상태와 칩. 일정표의 한 묶음을 펼칠 때 쓴다."""
    today = as_of()
    snap = Snapshot(db, src)
    stmt = select(Draft).order_by(Draft.scheduled_send_at, Draft.id)
    if day:
        lo = datetime.combine(day, time.min, tzinfo=schedule.TZ)
        stmt = stmt.where(Draft.scheduled_send_at >= lo, Draft.scheduled_send_at < lo + timedelta(days=1))
    for col, val in ((Draft.kind, kind), (Draft.event_id, event_id), (Draft.issue_date, issue_date)):
        if val:
            stmt = stmt.where(col == val)
    out = [item(d, snap, today) for d in db.scalars(stmt)]
    return [x for x in out if x["state"] == state_filter] if state_filter else out


# ================================================================ FR-122 가상 발송 (+ FR-108·119)
def send_recheck(d: Draft, snap: Snapshot) -> Optional[str]:
    """FR-108 보내기 직전 재검증. 이메일·참석·수신 동의가 지금도 맞는가."""
    if not W.valid_email(d.recipient_email):
        return "이메일 형식이 틀림"
    if d.kind in ("thank_you", "custom", "answer"):
        changed = A.recheck(d, snap.src, d.kind)
        if changed:
            return changed
        ctx = snap.src.get(d.participant_id, d.event_id)
        if d.kind == "answer" and ctx is not None and ctx.marketing_consent is True:
            return "수신 동의가 바뀜 (답변 메일 대신 맞춤 연락 대상)"
        return None
    if d.recipient_email.strip().lower() not in snap.consented():
        return "수신 동의가 없거나 바뀜"
    return None


def why_not_send(db: Session, snap: Snapshot, d: Draft) -> Optional[str]:
    """보내면 안 되는 이유. 없으면 None. 승인 자체가 없는 메일은 여기 오기 전에 걸러진다."""
    if d.status != "ready":
        return "초안 상태가 바뀜 (" + clean((d.reasons or ["확인 필요"])[0]) + ")"
    req = snap.reqs.get(d.id)
    if req is not None:
        ok, why = A.can_send(db, d)                      # FR-119: 승인됐고, 승인 뒤 안 바뀌었고, 영업 진행 중이면 '영업 중이지만 보내기'
        if not ok:
            return why
    elif snap.held(d):
        return A.HOLD_REASON
    if expired(d):
        return "행사 후 7일이 지나 보내지 않음"
    return send_recheck(d, snap)


def _approved(d: Draft, snap: Snapshot) -> bool:
    req = snap.reqs.get(d.id)
    if req is not None:
        return req.stage == APPROVED
    return d.approved_at is not None


def simulate(db: Session, src: ParticipantView, actor: str, role: str,
             draft_ids: Optional[Iterable[int]] = None) -> dict:
    """'시뮬레이션 실행': 예정 시각이 된 승인 메일을 가상 발송한다. 실제 메일은 보내지 않는다 (NFR-013).
    막힌 메일은 상태를 '발송 대기'로 두고 이유를 기록한다 (FR-123 ③). 승인 안 된 메일은 보내지 않는다 (FR-119)."""
    if role not in SEND_ROLES:
        raise PermissionError("가상 발송은 본부장·운영 매니저만 할 수 있습니다")
    snap = Snapshot(db, src)
    stmt = select(Draft).where(Draft.sent_at.is_(None), Draft.status != "excluded").order_by(Draft.scheduled_send_at, Draft.id)
    ids = list(dict.fromkeys(draft_ids)) if draft_ids else None
    if ids:
        stmt = stmt.where(Draft.id.in_(ids))
    stamp, stats, blocked = datetime.now(timezone.utc), Counter(), []
    for d in db.scalars(stmt):
        if not _approved(d, snap):
            if schedule.is_due(d.scheduled_send_at):
                stats["not_approved"] += 1               # 예정 시각이 지났는데 승인 안 됨 → 보내지 않음 (자동 승인 없음)
            continue
        if not schedule.is_due(d.scheduled_send_at):
            stats["not_due"] += 1
            continue
        reason = why_not_send(db, snap, d)
        if reason:
            stats["blocked"] += 1
            blocked.append({"draft_id": d.id, "subject": d.subject, "reason": reason})
            if snap.block_reason(d) != reason:            # 같은 이유는 한 번만 기록
                A._log(db, d, "send_blocked", APPROVED, APPROVED, actor, role, reason)
            continue
        d.sent_at = stamp
        A._log(db, d, "send", APPROVED, SENT, actor, role, "가상 발송 (실제 메일 아님)")
        stats["sent"] += 1
    db.commit()
    return {"virtual": True, "actor": actor, "sent": stats["sent"], "not_due": stats["not_due"],
            "not_approved": stats["not_approved"], "blocked": blocked}


# ================================================================ FR-125 승인 지연 알림
def _alert_stage(d: Draft, now_kst: datetime) -> Optional[str]:
    at = _local(d.scheduled_send_at)
    if at is None:
        return None
    if now_kst > at:
        return "overdue"
    if now_kst.date() >= at.date() - timedelta(days=1):
        return "d1"                                      # 하루 전, 또는 요청 때 이미 하루도 안 남았으면 그날 바로 (정책 ⑤)
    return None


def run_alerts(db: Session, src: ParticipantView) -> dict:
    """승인 대기 메일 중 D-1·기한 지남이 된 것을 오늘 알림 메일 한 통으로 묶어 본부장·운영 매니저에게 가상 발송한다.
    메일 하나·단계 하나에 한 번만 (최대 2번). 이미 보낸 단계는 다시 넣지 않는다."""
    today, now_kst = as_of(), schedule.now()
    snap = Snapshot(db, src)
    new: list[tuple[Draft, str]] = []
    rows = db.execute(select(ApprovalRequest, Draft).join(Draft, Draft.id == ApprovalRequest.draft_id)
                      .where(ApprovalRequest.stage == PENDING, Draft.sent_at.is_(None), Draft.status != "excluded"))
    for _, d in rows:
        if A.cannot_send(db, d):                      # 보낼 수 없는 메일은 재촉할 일도 없다
            continue
        stage = _alert_stage(d, now_kst)
        if stage and stage not in snap.alerts[d.id]:
            new.append((d, stage))
    if not new:
        return {"created": 0, "mail_id": None}
    mail = db.scalar(select(AlertMail).where(AlertMail.alert_date == today))
    if mail is None:
        mail = AlertMail(alert_date=today, recipients=ALERT_RECIPIENTS, subject="")
        db.add(mail)
        db.flush()
    for d, stage in new:
        db.add(ApprovalAlert(draft_id=d.id, stage=stage, mail_id=mail.id, deadline_at=d.scheduled_send_at))
    db.flush()
    counts = Counter(db.scalars(select(ApprovalAlert.stage).where(ApprovalAlert.mail_id == mail.id)))
    mail.subject = (f"[승인 지연 알림] {today:%m.%d} · 하루 전 {counts.get('d1', 0)}건 · 기한 지남 {counts.get('overdue', 0)}건 "
                    f"(가상 발송, 받는 사람: 본부장·운영 매니저)")
    db.commit()
    return {"created": len(new), "mail_id": mail.id, "d1": sum(s == "d1" for _, s in new),
            "overdue": sum(s == "overdue" for _, s in new)}


def _outcome(d: Draft, req: Optional[ApprovalRequest]) -> str:
    if d.sent_at:
        return "보냄"
    if req is None:
        return "아직 대기"
    return {APPROVED: "승인됨", REJECTED: "반려됨"}.get(req.stage, "아직 대기")


def alert_body(m: AlertMail, its: list[dict]) -> str:
    """알림 메일 미리보기 본문 (가상 발송). 메일 이름·단계·기한을 한 줄씩."""
    lines = [f"본부장님, 운영 매니저님께", "",
             f"{m.alert_date:%m월 %d일} 기준으로 승인을 기다리는 메일 중 기한이 가까웠거나 지난 메일이 있습니다.", ""]
    for stage, title in (("d1", "■ 기한 하루 전"), ("overdue", "■ 기한 지남")):
        rows = [i for i in its if i["stage"] == stage]
        if rows:
            lines.append(f"{title} ({len(rows)}건)")
            lines += [f"- [{i['kind_label']}] {i['title']} · {i['subject']} · 기한 {i['deadline_at'][5:16].replace('T', ' ')}"
                      for i in rows]
            lines.append("")
    lines.append("승인 현황(H-08)에서 확인해 주십시오. 이 메일은 가상 발송이며 실제로 보내지 않았습니다.")
    return "\n".join(lines)


def list_alerts(db: Session, src: ParticipantView, limit: int = 30) -> dict:
    """알림 메일 목록 (최근 것부터): 보낸 시각, 받는 사람, 묶인 메일 수, 메일별 단계·기한·처리 결과."""
    reqs = {r.draft_id: r for r in db.scalars(select(ApprovalRequest))}
    mails = list(db.scalars(select(AlertMail).order_by(AlertMail.id.desc()).limit(min(max(limit, 1), 100))))
    out, waiting = [], 0
    for m in mails:
        rows = db.execute(select(ApprovalAlert, Draft).join(Draft, Draft.id == ApprovalAlert.draft_id)
                          .where(ApprovalAlert.mail_id == m.id).order_by(ApprovalAlert.stage, Draft.id))
        its = []
        for a, d in rows:
            res = _outcome(d, reqs.get(d.id))
            waiting += res == "아직 대기"
            its.append({"draft_id": d.id, "kind_label": A.KIND_LABEL.get(d.kind, d.kind), "title": _title(d, src),
                        "subject": d.subject, "stage": a.stage, "stage_label": ALERT_STAGE_LABEL[a.stage],
                        "deadline_at": _local(a.deadline_at).isoformat(), "outcome": res})
        out.append({"id": m.id, "alert_date": m.alert_date.isoformat(), "sent_at": _local(m.sent_at).isoformat(),
                    "recipients": ["본부장" if r == "head" else "운영 매니저" for r in m.recipients],
                    "subject": m.subject, "body": alert_body(m, its), "count": len(its), "items": its})
    return {"mails": out, "still_waiting": waiting}
