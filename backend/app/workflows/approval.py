"""승인 흐름 (FR-109~120). C 파트.

요청(109) → 대기 목록(110) → 승인: 행사·종류 묶음(111·112) / 한 통씩(113·114) → 반려(117) → 고쳐서 다시 요청(118).
승인은 본부장. 본부장이 맡긴 기간·종류에만 운영 매니저가 '본부장 대신 승인'(115·116).
승인되면 초안(drafts)의 approved_by·approved_at 을 채운다 → 김선화 가상 발송 코드가 이 값으로 발송 여부를 판단(119).
모든 변경은 approval_logs 에 남는다(120).

--- 아래는 처음 만든 요청·대기 목록 부분 설명 ---

- 매니저·본부장이 준비 완료(ready) 초안의 승인을 요청한다 (FR-109).
- 답변 필요·막힘·제외·이미 보낸 초안은 요청할 수 없다. 사유를 그대로 돌려준다.
- 요청한 뒤 문안이 바뀌면(초안 버전이 달라지면) 그 요청은 '다시 요청 필요'가 된다 (권한정책 3장 2번).
- 승인 대기 목록은 본부장·매니저가 본다 (FR-110). 승인 자체는 다음 단계(FR-111~116)에서 본부장 권한으로 붙인다.
- 한 통씩 확인할 메일(대표·임원, 연락 희망, 검사 경고)은 김선화 코드의 individual_reasons 규칙을 그대로 쓴다.
  여기에 미동의 질문자에게 가는 답변 메일을 더한다 (FR-114 정책).

메일 초안 테이블(drafts)은 B 소유라 여기서는 읽기만 한다.
"""
from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.modules.communications import service as comm
from app.modules.communications import history as mail_history, schedule, thank_you
from app.modules.communications.models import Draft
from app.modules.participants.b_view import ParticipantView
from app.modules.sales.models import SalesHandoff
from app.workflows.screen_text import clean, clean_all
from app.security.models import UserAccount
from app.security.roles import ROLE_LABEL
from app.workflows.models import (APPROVED, PENDING, REJECTED, STAGE_LABEL, ApprovalDelegation, ApprovalLog,
                                  ApprovalRequest)

REQUEST_ROLES = ("head", "ops")
VIEW_ROLES = ("head", "ops")
KIND_LABEL = {"thank_you": "감사 메일", "custom": "맞춤 연락", "answer": "답변 메일", "regular": "정기 콘텐츠",
              "newsletter": "뉴스레터"}
KST = ZoneInfo("Asia/Seoul")
STATUS_LABEL = {"needs_answer": "답변 필요", "blocked": "막힘", "excluded": "제외"}


@dataclass
class RequestResult:
    draft_id: int
    ok: bool
    message: str
    reasons: list[str] = field(default_factory=list)


def mail_kind(d: Draft, src: ParticipantView) -> str:
    """화면에 보일 메일 종류. B 코드가 답변 메일(answer)·뉴스레터(newsletter)를 따로 만들므로 초안 종류를 그대로 쓴다."""
    return d.kind


def individual_reasons(db: Session, d: Draft, src: ParticipantView) -> list[str]:
    ctx = src.get(d.participant_id, d.event_id) if d.participant_id and d.event_id else None
    why = list(comm.individual_reasons(ctx, d.policy))
    kind = mail_kind(d, src)
    if kind == "answer":
        why.append("답변 메일은 한 통씩 확인")
    if sales_hold(db, d, kind):
        why.append(HOLD_REASON)
    return why


HOLD_REASON = "보류 · 영업팀에 넘어감"           # consent reasons.hold_label 과 같은 문구 (12-02 결정)
HOLD_RELEASE = "영업 중이지만 보내기"
_OLD_HOLD = ("보류(영업 진행 중)",)                # 예전 문구로 저장된 요청도 지금 기준으로 다시 본다


def _is_hold_text(r: str) -> bool:
    return r == HOLD_REASON or r.startswith(_OLD_HOLD)


def current_reasons(db: Session, d: Draft, req: "ApprovalRequest", kind: str, hold: Optional[bool] = None) -> list[str]:
    """한 통씩 확인할 이유를 지금 기준으로: 요청 때 저장한 이유에서 영업 보류 문구는 빼고,
    지금도 그 행사로 영업팀에 넘어가 있으면 HOLD_REASON 을 붙인다 (인계가 바뀌거나 문구가 바뀌어도 맞게)."""
    reasons = [r for r in clean_all(req.individual_reasons) if not _is_hold_text(r)]
    if sales_hold(db, d, kind) if hold is None else hold:
        reasons.append(HOLD_REASON)
    return reasons


def sales_hold(db: Session, d: Draft, kind: Optional[str] = None) -> bool:
    """메일정책 §3.2·§7, 권한정책 v0.9 §5.2: 그 행사로 영업팀에 넘어간 고객(사람 × 행사)의
    맞춤 연락·답변 메일만 보류한다. 다른 행사의 맞춤·답변, 감사 메일·정기 콘텐츠·뉴스레터는 그대로 나간다 (사용자 결정 12-02).
    풀 수 있는 사람은 본부장뿐이고 한 통씩 '영업 중이지만 보내기'로 승인한다."""
    if (kind or d.kind) not in ("custom", "answer") or not d.participant_id or not d.event_id:
        return False
    return db.scalar(select(SalesHandoff.id).where(SalesHandoff.participant_id == d.participant_id,
                                                   SalesHandoff.event_id == d.event_id).limit(1)) is not None


def _log(db: Session, d: Draft, action: str, from_stage: Optional[str], to_stage: str, actor: str, role: str,
         note: Optional[str] = None) -> None:
    db.add(ApprovalLog(draft_id=d.id, action=action, from_stage=from_stage, to_stage=to_stage, actor=actor,
                       actor_role=role, draft_version=d.version, note=note))


def cannot_send(db: Session, d: Draft) -> Optional[str]:
    """승인해도 보낼 수 없는 메일이면 그 이유. 승인 대기에서 '보낼 수 없음'으로 따로 묶고 승인·발송을 막는다.
    - 이미 감사 메일을 보낸 행사(과거 발송 기록)의 감사 메일 → 승인하면 한 번 더 나간다
    - 행사 후 7일(최대 기한)이 지난 맞춤·답변 메일 → 메일 정책 §3.2 로 보내지 않는다"""
    if d.sent_at:
        return None
    if d.kind == "thank_you" and d.event_id:
        past = mail_history.past_sent_on(db, d.event_id)
        if past:
            return f"이미 보냄: {past.month:02d}.{past.day:02d}에 이 행사 감사 메일을 보낸 기록이 있습니다"
    if d.deadline_at and schedule.now() > d.deadline_at:
        return "보낼 수 없음: 행사 후 7일이 지났습니다"
    return None


EXCLUDED_BY_CLEANUP = "승인 현황에서 정리: "      # 발송 제외 이유 앞에 붙는다


def is_stale(req: ApprovalRequest, d: Draft) -> bool:
    """요청한 뒤 문안이 바뀌었거나 승인할 수 없는 상태가 됐는가."""
    return req.draft_version != d.version or d.status != "ready" or d.sent_at is not None


def request_one(db: Session, src: ParticipantView, d: Draft, actor: str, role: str) -> RequestResult:
    if role not in REQUEST_ROLES:
        raise PermissionError("승인 요청은 운영 매니저·본부장만 할 수 있습니다")
    if d.sent_at:
        return RequestResult(d.id, False, "이미 발송 처리된 메일입니다")
    blocked = cannot_send(db, d)
    if blocked:
        return RequestResult(d.id, False, blocked)
    if d.status != "ready":
        return RequestResult(d.id, False, f"'{STATUS_LABEL.get(d.status, d.status)}' 상태라 승인을 요청할 수 없습니다",
                             clean_all(d.reasons))
    req = db.get(ApprovalRequest, d.id)
    if req and req.stage == REJECTED and req.draft_version == d.version:
        return RequestResult(d.id, False, "반려된 메일입니다. 문안을 고친 뒤 다시 요청해 주십시오",
                             [req.note] if req.note else [])
    if req and not is_stale(req, d) and req.stage == PENDING:
        return RequestResult(d.id, False, "이미 승인 대기 중입니다")
    if req and not is_stale(req, d) and req.stage == APPROVED:
        return RequestResult(d.id, False, "이미 승인된 메일입니다")
    if req is None and d.approved_at:
        return RequestResult(d.id, False, "이미 승인된 메일입니다")

    why = individual_reasons(db, d, src)
    before = req.stage if req else None
    req = req or ApprovalRequest(draft_id=d.id)
    req.stage, req.draft_version = PENDING, d.version
    req.individual, req.individual_reasons = bool(why), why
    req.requested_by, req.requested_role, req.requested_at = actor, role, datetime.now(timezone.utc)
    req.decided_by = req.decided_at = req.note = None
    db.add(req)
    _log(db, d, "request", before, PENDING, actor, role, "다시 요청" if before else None)
    return RequestResult(d.id, True, "승인 대기로 올렸습니다", why)


def request_many(db: Session, src: ParticipantView, draft_ids: Iterable[int], actor: str, role: str) -> dict:
    """여러 초안을 한 번에 승인 요청. 요청할 수 없는 초안은 건너뛰고 이유를 돌려준다."""
    results = []
    for draft_id in dict.fromkeys(draft_ids):
        d = db.get(Draft, draft_id)
        results.append(RequestResult(draft_id, False, "초안이 없습니다") if d is None
                       else request_one(db, src, d, actor, role))
    db.commit()
    return {"requested": sum(r.ok for r in results), "skipped": sum(not r.ok for r in results),
            "results": [r.__dict__ for r in results]}


def _item(db: Session, d: Draft, req: ApprovalRequest, src: ParticipantView) -> dict:
    ctx = src.get(d.participant_id, d.event_id) if d.participant_id and d.event_id else None
    ev = src.events.get(d.event_id) if d.event_id else None
    kind = mail_kind(d, src)
    delay = thank_you.delay_reason(d, as_of())
    hold = sales_hold(db, d, kind)
    reasons = current_reasons(db, d, req, kind, hold)
    return {
        "draft_id": d.id, "kind": kind, "kind_label": KIND_LABEL.get(kind, kind),
        "event_id": d.event_id, "event_name": ev.name if ev else None,
        "issue_date": d.issue_date.isoformat() if d.issue_date else None,
        "recipient": {"name": ctx.name if ctx else None, "company": ctx.company if ctx else None,
                      "job_title": ctx.job_title if ctx else None, "email": d.recipient_email},
        "subject": d.subject, "stage": req.stage, "stage_label": STAGE_LABEL[req.stage],
        "individual": bool(reasons), "individual_reasons": reasons, "sales_hold": hold,
        "requested_by": req.requested_by, "requested_at": req.requested_at.isoformat(),
        "scheduled_send_at": d.scheduled_send_at.isoformat() if d.scheduled_send_at else None,
        "delay": delay, "policy_warnings": warning_count(d.policy),
        "personalization": list(d.personalization or []),      # FR-205 이렇게 맞춰 쓴 이유 (질문·관심 분야·지난 기록)
    }


log = logging.getLogger(__name__)


def warning_count(policy: Optional[dict]) -> int:
    """정책 검사 경고 수. PolicyReport 는 warnings 를 숫자로 저장한다. 예전·다른 모양(목록)도 받는다."""
    w = (policy or {}).get("warnings")
    if isinstance(w, bool) or w is None:
        return 0
    if isinstance(w, int):
        return max(w, 0)
    try:
        return len(w)
    except TypeError:
        return 0


def _safe_item(db: Session, d: Draft, req: "ApprovalRequest", src: ParticipantView, broken: list[int]) -> Optional[dict]:
    """메일 한 통을 못 그려도 목록 전체(승인 현황·대시보드·알림)가 멈추지 않게, 그 한 통만 빼고 센다."""
    try:
        return _item(db, d, req, src)
    except Exception:                                   # noqa: BLE001 — 한 통 때문에 화면 전체가 500 이 되지 않게
        log.exception("승인 목록: 초안 %s 을 그리지 못해 뺌", d.id)
        broken.append(d.id)
        return None


def queue(db: Session, src: ParticipantView, kind: Optional[str] = None, event_id: Optional[str] = None) -> dict:
    """FR-110 승인 대기 목록. 요청한 뒤 문안이 바뀐 메일은 목록에서 빼고 '다시 요청 필요'로 따로 센다."""
    items, stale, broken, unsendable = [], [], [], []
    rows = db.execute(select(ApprovalRequest, Draft).join(Draft, Draft.id == ApprovalRequest.draft_id)
                      .where(ApprovalRequest.stage == PENDING).order_by(ApprovalRequest.requested_at, Draft.id))
    for req, d in rows:
        if d.status == "excluded":                     # 발송 제외된 메일은 다시 요청할 일도 없다
            continue
        if is_stale(req, d):
            stale.append(d.id)
            continue
        it = _safe_item(db, d, req, src, broken)
        if it is None or (kind and it["kind"] != kind):
            continue
        if event_id and d.event_id != event_id:
            continue
        blocked = cannot_send(db, d)
        if blocked:
            unsendable.append({**it, "blocked_reason": blocked})
            continue
        items.append(it)

    groups: dict[tuple, dict] = {}
    for it in items:
        g = groups.setdefault((it["event_id"], it["kind"]), {
            "event_id": it["event_id"], "event_name": it["event_name"], "kind": it["kind"],
            "kind_label": it["kind_label"], "count": 0, "batch": 0, "individual": 0})
        g["count"] += 1
        g["individual" if it["individual"] else "batch"] += 1
    by_kind = Counter(it["kind"] for it in items)
    rejected = []                                       # H-08 '반려' 탭 (FR-118): 고쳐서 다시 요청할 메일
    for req, d in db.execute(select(ApprovalRequest, Draft).join(Draft, Draft.id == ApprovalRequest.draft_id)
                             .where(ApprovalRequest.stage == REJECTED).order_by(ApprovalRequest.decided_at.desc())):
        it = _safe_item(db, d, req, src, broken)
        if it is None or (kind and it["kind"] != kind) or (event_id and d.event_id != event_id):
            continue
        rejected.append({**it, "reason": req.note, "rejected_by": req.decided_by,
                         "rejected_at": req.decided_at.isoformat() if req.decided_at else None,
                         "fixed": req.draft_version != d.version})
    # 숫자 카드(대시보드·승인 현황): 승인된 초안 수 — 어느 화면에서 승인했든 — 와 그중 오늘(실제 날짜) 승인한 수
    done_q = select(Draft.approved_at).where(Draft.approved_at.is_not(None), Draft.status != "excluded")
    if kind:
        done_q = done_q.where(Draft.kind == kind)
    if event_id:
        done_q = done_q.where(Draft.event_id == event_id)
    done = list(db.scalars(done_q))
    today = datetime.now(timezone.utc).astimezone(KST).date()
    return {
        "as_of": as_of().isoformat(),
        "summary": {"total": len(items), "individual": sum(it["individual"] for it in items),
                    "delayed": sum(bool(it["delay"]) for it in items),
                    "by_kind": {KIND_LABEL.get(k, k): n for k, n in by_kind.items()},
                    "needs_re_request": len(stale), "unreadable": len(broken), "unsendable": len(unsendable),
                    "approved": len(done), "approved_today": sum(1 for a in done if a.astimezone(KST).date() == today)},
        "groups": sorted(groups.values(), key=lambda g: (g["event_id"] or "", g["kind"])),
        "items": items,
        "rejected": rejected,
        "unsendable": unsendable,
        "needs_re_request_draft_ids": stale,
    }


def _names(db: Session) -> dict[str, str]:
    """로그인 아이디 → 화면에 보일 이름. 계정에 없는 아이디(예: 예전 web.head)는 역할 이름으로 보인다."""
    return {u.login_id: u.display_name for u in db.scalars(select(UserAccount))}


def actor_name(names: dict[str, str], actor: str, role: Optional[str]) -> str:
    return names.get(actor) or ROLE_LABEL.get(role or "", actor)


def history(db: Session, draft_id: int) -> list[dict]:
    """FR-120 메일 한 통의 승인 기록 (오래된 것부터)."""
    names = _names(db)
    return [{"id": x.id, "action": x.action, "from_stage": x.from_stage,
             "from_label": STAGE_LABEL.get(x.from_stage) if x.from_stage else None,
             "to_stage": x.to_stage, "to_label": STAGE_LABEL.get(x.to_stage, x.to_stage), "actor": x.actor,
             "actor_name": actor_name(names, x.actor, x.actor_role),
             "actor_role": x.actor_role, "draft_version": x.draft_version, "note": clean(x.note),
             "created_at": x.created_at.isoformat()}
            for x in db.scalars(select(ApprovalLog).where(ApprovalLog.draft_id == draft_id).order_by(ApprovalLog.id))]


def recent_logs(db: Session, src: ParticipantView, limit: int = 30) -> list[dict]:
    """H-08 ④ 승인 이력: 최근 승인·반려·요청 기록 (메일 이름·시각·한 사람·결과)."""
    out, names = [], _names(db)
    rows = db.execute(select(ApprovalLog, Draft).join(Draft, Draft.id == ApprovalLog.draft_id)
                      .order_by(ApprovalLog.id.desc()).limit(min(max(limit, 1), 200)))
    for x, d in rows:
        ev = src.events.get(d.event_id) if d.event_id else None
        kind = mail_kind(d, src)
        out.append({"id": x.id, "draft_id": d.id, "kind": kind, "kind_label": KIND_LABEL.get(kind, kind),
                    "event_name": ev.name if ev else None, "subject": d.subject, "action": x.action,
                    "to_label": STAGE_LABEL.get(x.to_stage, x.to_stage), "actor": x.actor, "actor_role": x.actor_role,
                    "actor_name": actor_name(names, x.actor, x.actor_role),
                    "note": clean(x.note), "created_at": x.created_at.isoformat()})
    return out


def permissions(db: Session, actor: str, role: str) -> dict:
    """지금 사용자가 메일 종류별로 승인할 수 있는가 (화면 버튼 켜기·끄기용). 서버는 승인할 때 다시 확인한다."""
    kinds = {}
    for k in KIND_LABEL:
        batch_ok, delegated, why = authority(db, actor, role, k, False)
        ind_ok, _, _ = authority(db, actor, role, k, True)
        kinds[k] = {"batch": batch_ok, "individual": ind_ok, "delegated": delegated, "reason": why or None}
    active = [x for x in list_delegations(db) if x["active"] and x["delegate"] in (None, actor)]
    return {"role": role, "actor": actor, "kinds": kinds, "active_delegations": active}


# ================================================================ 승인 맡기기 (FR-115·116)
class ApprovalError(ValueError):
    """승인할 수 없음. problems 에 메일별 이유를 담는다 (하나라도 있으면 아무것도 승인하지 않는다)."""

    def __init__(self, message: str, problems: Optional[list[dict]] = None):
        super().__init__(message)
        self.problems = problems or []


DELEGATABLE = tuple(KIND_LABEL)


def ops_managers(db: Session) -> list[dict]:
    """승인을 맡길 수 있는 사람: 쓰는 중인 운영 매니저 계정."""
    rows = db.scalars(select(UserAccount).where(UserAccount.role == "ops", UserAccount.active.is_(True))
                      .order_by(UserAccount.display_name, UserAccount.login_id))
    return [{"login_id": u.login_id, "name": u.display_name} for u in rows]


def _delegation(x: ApprovalDelegation, names: Optional[dict] = None) -> dict:
    today = as_of()
    active = x.canceled_at is None and x.start_date <= today <= x.end_date
    return {"id": x.id, "delegate": x.delegate,
            "delegate_name": (names or {}).get(x.delegate) if x.delegate else None, "kinds": x.kinds,
            "kind_labels": [KIND_LABEL.get(k, k) for k in x.kinds], "include_individual": x.include_individual,
            "start_date": x.start_date.isoformat(), "end_date": x.end_date.isoformat(), "active": active,
            "created_by": x.created_by, "canceled_by": x.canceled_by,
            "canceled_at": x.canceled_at.isoformat() if x.canceled_at else None}


def create_delegation(db: Session, *, actor: str, role: str, kinds: list[str], start_date, end_date,
                      include_individual: bool = False, delegate: Optional[str] = None) -> dict:
    """본부장이 시작일·종료일·메일 종류·한 통씩 메일 포함 여부를 정해 운영 매니저에게 승인을 맡긴다."""
    if role != "head":
        raise PermissionError("승인 맡기기는 본부장만 정할 수 있습니다")
    bad = [k for k in kinds if k not in DELEGATABLE]
    if not kinds or bad:
        raise ApprovalError(f"메일 종류를 골라 주십시오 ({', '.join(KIND_LABEL.values())})")
    if start_date > end_date:
        raise ApprovalError("시작일이 종료일보다 늦을 수 없습니다")
    if end_date < as_of():
        raise ApprovalError("이미 지난 기간입니다")
    delegate = (delegate or "").strip() or None
    if delegate and delegate not in {m["login_id"] for m in ops_managers(db)}:
        raise ApprovalError("맡길 사람은 운영 매니저 목록에서 골라 주십시오")
    x = ApprovalDelegation(delegate=delegate, kinds=list(dict.fromkeys(kinds)),
                           include_individual=include_individual, start_date=start_date, end_date=end_date,
                           created_by=actor)
    db.add(x)
    db.commit()
    return _delegation(x, _names(db))


def cancel_delegation(db: Session, delegation_id: int, *, actor: str, role: str) -> dict:
    if role != "head":
        raise PermissionError("승인 맡기기는 본부장만 취소할 수 있습니다")
    x = db.get(ApprovalDelegation, delegation_id)
    if x is None:
        raise LookupError("맡긴 기록이 없습니다")
    if x.canceled_at is None:
        x.canceled_by, x.canceled_at = actor, datetime.now(timezone.utc)
        db.commit()
    return _delegation(x, _names(db))


def list_delegations(db: Session) -> list[dict]:
    names = _names(db)
    return [_delegation(x, names) for x in db.scalars(select(ApprovalDelegation).order_by(ApprovalDelegation.id.desc()))]


def authority(db: Session, actor: str, role: str, kind: str, individual: bool) -> tuple[bool, bool, str]:
    """(승인 가능?, 본부장 대신?, 안 되는 이유). 본부장은 항상 가능. 매니저는 맡긴 기간·종류일 때만."""
    if role == "head":
        return True, False, ""
    if role != "ops":
        return False, False, "승인은 본부장만 할 수 있습니다"
    today = as_of()
    for x in db.scalars(select(ApprovalDelegation).where(ApprovalDelegation.canceled_at.is_(None),
                                                         ApprovalDelegation.start_date <= today,
                                                         ApprovalDelegation.end_date >= today)):
        if kind in x.kinds and (x.delegate in (None, actor)) and (x.include_individual or not individual):
            return True, True, ""
    return False, False, "본부장 승인 대기 (맡긴 기간·종류가 아니면 운영 매니저는 볼 수만 있습니다)"


# ================================================================ 승인 (FR-111~114)
def recheck(d: Draft, src: ParticipantView, kind: str) -> Optional[str]:
    """FR-108 승인 직전에 발송 조건을 다시 본다: 참석 여부, 이메일, 수신 동의.
    요청한 뒤 명단·동의가 바뀌었으면 승인하지 않고 이유를 돌려준다 (초안을 다시 만들거나 확인해야 함)."""
    if not (d.participant_id and d.event_id):
        return None                                   # 정기 콘텐츠 등 행사에 묶이지 않은 메일은 B 발송 단계에서 확인
    ctx = src.get(d.participant_id, d.event_id)
    if ctx is None:
        return "참가자 기록을 찾을 수 없음"
    if ctx.attended is not True:
        return "불참으로 바뀜"
    if (ctx.email or "") != d.recipient_email:
        return "이메일이 바뀜"
    if kind == "custom" and ctx.marketing_consent is not True:
        return "수신 동의가 바뀜 (맞춤 연락은 동의한 분에게만)"
    return None


def _check(db: Session, src: ParticipantView, draft_id: int, actor: str, role: str, batch: bool):
    """승인 전 검사. 문제가 있으면 (None, 이유), 없으면 ((req, d, kind, delegated), None)."""
    d = db.get(Draft, draft_id)
    if d is None:
        return None, "초안이 없습니다"
    req = db.get(ApprovalRequest, draft_id)
    if req is None or req.stage != PENDING:
        return None, f"승인 대기 중인 메일이 아닙니다 ({STAGE_LABEL.get(req.stage, '요청 전') if req else '요청 전'})"
    blocked = cannot_send(db, d)
    if blocked:
        return None, blocked
    if is_stale(req, d):
        return None, "요청한 뒤 문안이 바뀌었거나 승인할 수 없는 상태입니다. 다시 요청해 주십시오"
    kind = mail_kind(d, src)
    reasons = current_reasons(db, d, req, kind)
    if batch and reasons:
        return None, "한 통씩 확인할 메일입니다: " + " / ".join(reasons)
    changed = recheck(d, src, kind)
    if changed:
        return None, "발송 조건 재검증: " + changed
    if sales_hold(db, d, kind):
        if batch:
            return None, HOLD_REASON
        if role != "head":
            return None, "보류 · 영업팀에 넘어감: 본부장만 한 통씩 보낼 수 있습니다 (본부장 승인 대기)"
    ok, delegated, why = authority(db, actor, role, kind, bool(reasons))
    if not ok:
        return None, why
    return (req, d, kind, delegated), None


def approve(db: Session, src: ParticipantView, draft_ids: list[int], actor: str, role: str,
            note: Optional[str] = None) -> dict:
    """체크한 메일을 승인한다. **하나라도 문제가 있으면 하나도 승인하지 않는다** (FR-112 ②).
    한 통씩 확인할 메일(FR-113·114)은 여러 통과 함께 승인할 수 없다."""
    ids = list(dict.fromkeys(draft_ids))
    if not ids:
        raise ApprovalError("승인할 메일을 골라 주십시오")
    batch = len(ids) > 1
    ok, problems = [], []
    for i in ids:
        got, why = _check(db, src, i, actor, role, batch)
        (ok.append(got) if got else problems.append({"draft_id": i, "reason": why}))
    if problems:
        if all("본부장" in p["reason"] and "대기" in p["reason"] for p in problems):
            raise PermissionError(problems[0]["reason"])
        raise ApprovalError(f"{len(problems)}통을 승인할 수 없어 아무것도 승인하지 않았습니다", problems)

    stamp = datetime.now(timezone.utc)
    for req, d, kind, delegated in ok:
        req.stage, req.decided_by, req.decided_at = APPROVED, actor, stamp
        d.approved_by = f"{actor} (본부장 대신 승인)" if delegated else actor     # 김선화 가상 발송이 이 값을 본다
        d.approved_at = stamp
        text = " · ".join(x for x in ((note or ("묶음 승인" if batch else "한 통 승인")),
                                     "본부장 대신 승인" if delegated else "",
                                     HOLD_RELEASE if sales_hold(db, d, kind) else "") if x)
        req.note = text
        _log(db, d, "approve", PENDING, APPROVED, actor, role, text)
    db.commit()
    return {"approved": len(ok), "draft_ids": [d.id for _, d, _, _ in ok],
            "delegated": any(x[3] for x in ok), "stage_label": STAGE_LABEL[APPROVED]}


def approve_group(db: Session, src: ParticipantView, event_id: Optional[str], kind: str, actor: str, role: str,
                  exclude: Optional[list[int]] = None, dry_run: bool = False) -> dict:
    """FR-111 감사 메일 행사 공통 승인 · FR-112 행사별 묶음 승인.
    묶음 = 행사 + 메일 종류. 한 통씩 확인할 메일은 자동으로 빠지고, 체크를 푼 메일(exclude)도 빠진다.
    dry_run=true 이면 승인하지 않고 확인 창 내용(승인할 통수, 빠진 메일과 이유)만 돌려준다 (FR-112 ④)."""
    exclude = set(exclude or [])
    items = [it for it in queue(db, src, kind, event_id)["items"] if it["event_id"] == event_id]
    take = [it["draft_id"] for it in items if not it["individual"] and it["draft_id"] not in exclude]
    left = ([{"draft_id": it["draft_id"], "reason": " / ".join(it["individual_reasons"])} for it in items if it["individual"]]
            + [{"draft_id": i, "reason": "체크를 풀어 이번 묶음에서 뺌"} for i in exclude if i in {x["draft_id"] for x in items}])
    ev = src.events.get(event_id) if event_id else None
    label = f"묶음 승인 · {ev.name if ev else '정기'} · {KIND_LABEL.get(kind, kind)} · {len(take)}통"
    ok, _, why = authority(db, actor, role, kind, False)
    summary = {"event_id": event_id, "kind": kind, "kind_label": KIND_LABEL.get(kind, kind), "will_approve": len(take),
               "draft_ids": take, "left_out": left, "can_approve": ok, "cannot_reason": why or None, "label": label}
    if dry_run:
        return summary
    if not take:
        raise ApprovalError("이 묶음에 한꺼번에 승인할 메일이 없습니다")
    return {**summary, **approve(db, src, take, actor, role, label)}


# ================================================================ 반려 · 승인 취소 (FR-116·117)
def reject(db: Session, src: ParticipantView, draft_id: int, reason: str, actor: str, role: str) -> dict:
    """FR-117 부적절한 문안 반려. 이유 필수. 반려는 한 통씩."""
    reason = (reason or "").strip()
    if len(reason) < 2:
        raise ApprovalError("반려 이유를 적어 주십시오")
    got, why = _check(db, src, draft_id, actor, role, batch=False)
    if not got:
        if "본부장" in why and "대기" in why:
            raise PermissionError(why)
        raise ApprovalError(why)
    req, d, _, delegated = got
    req.stage, req.decided_by, req.decided_at, req.note = REJECTED, actor, datetime.now(timezone.utc), reason
    _log(db, d, "reject", PENDING, REJECTED, actor, role, reason + (" · 본부장 대신" if delegated else ""))
    db.commit()
    return {"draft_id": d.id, "stage": REJECTED, "stage_label": STAGE_LABEL[REJECTED], "reason": reason}


def cancel_approval(db: Session, draft_id: int, reason: str, actor: str, role: str) -> dict:
    """FR-116 본부장은 '보냄' 전이면 승인을 취소해 승인 대기로 되돌릴 수 있다 (대리 승인 포함)."""
    if role != "head":
        raise PermissionError("승인 취소는 본부장만 할 수 있습니다")
    d = db.get(Draft, draft_id)
    req = db.get(ApprovalRequest, draft_id)
    if d is None or req is None or req.stage != APPROVED:
        raise ApprovalError("승인된 메일이 아닙니다")
    if d.sent_at:
        raise ApprovalError("이미 발송 처리된 메일은 취소할 수 없습니다")
    req.stage, req.decided_by, req.decided_at, req.note = PENDING, None, None, (reason or "").strip() or None
    d.approved_by = d.approved_at = None
    _log(db, d, "cancel", APPROVED, PENDING, actor, role, req.note)
    db.commit()
    return {"draft_id": d.id, "stage": PENDING, "stage_label": STAGE_LABEL[PENDING]}


def exclude_unsendable(db: Session, draft_ids: list[int], actor: str, role: str) -> dict:
    """'보낼 수 없음' 메일을 한 번에 정리한다: 발송 제외로 바꾸고 이유를 남긴다. 보낼 수 있는 메일은 건드리지 않는다."""
    if role not in REQUEST_ROLES:
        raise PermissionError("정리는 운영 매니저·본부장만 할 수 있습니다")
    done, skipped = [], []
    for i in dict.fromkeys(draft_ids):
        d, req = db.get(Draft, i), db.get(ApprovalRequest, i)
        why = cannot_send(db, d) if d is not None else None
        if d is None or req is None or req.stage != PENDING or not why:
            skipped.append(i)
            continue
        d.status, d.reasons = "excluded", [EXCLUDED_BY_CLEANUP + why]
        d.approved_by = d.approved_at = None
        _log(db, d, "exclude", PENDING, PENDING, actor, role, why)
        done.append(i)
    db.commit()
    return {"excluded": len(done), "draft_ids": done, "skipped": skipped}


def can_send(db: Session, d: Draft) -> tuple[bool, str]:
    """FR-119 보낼 수 있는가: 이 흐름에서 승인됐고, 승인 뒤 문안이 바뀌지 않았고, 아직 안 보냄.
    (가상 발송 FR-122 를 만들 때 이 함수로 막는다. 김선화 감사 메일 가상 발송은 approved_at 으로 같은 규칙을 지킨다.)"""
    req = db.get(ApprovalRequest, d.id)
    if d.sent_at:
        return False, "이미 발송 처리됨"
    blocked = cannot_send(db, d)
    if blocked:
        return False, blocked
    if req is None or req.stage != APPROVED or not d.approved_at:
        return False, "승인되지 않은 메일은 보낼 수 없습니다"
    if req.draft_version != d.version or d.status != "ready":
        return False, "승인한 뒤 문안이 바뀌어 다시 승인이 필요합니다"
    if sales_hold(db, d) and HOLD_RELEASE not in (req.note or ""):
        return False, "보류 · 영업팀에 넘어감: 승인 뒤 이 행사로 영업팀에 넘어간 고객입니다. 본부장이 '영업 중이지만 보내기'로 다시 승인해야 합니다"
    return True, ""
