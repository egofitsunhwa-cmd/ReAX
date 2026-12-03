"""연락 기준 정의 · 값 검사 · 저장 (FR-105).

한지원 담당 항목만 둔다: 수신 동의 규칙(FR-100~104·107·108·199), 대표·임원 직함(FR-113·132), 영업 인계 기한(FR-137).
다른 사람 요구사항의 값(발송 시각·맞춤 연락 기한·업무 시간·쉬는 날·정기 콘텐츠 요일·미승인 알림·회신 기한)은 여기서 다루지 않는다
— 그 값은 각자의 코드가 그대로 갖는다. 다른 코드는 get_value 로 읽어 갈 수 있다(덮어쓰지 않음, hooks.py 참고).
값은 바꾼 뒤 새로 만드는 초안부터 적용된다.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.consent.models import ContactCriteriaHistory, ContactCriteriaRequest, ContactCriterion

OWNER_CONSENT = "한지원"


@dataclass(frozen=True)
class Item:
    key: str
    group: str            # 화면 묶음
    label: str
    type: str             # bool | int | list
    default: Any
    fr: str
    owner: str = OWNER_CONSENT
    editable: bool = True  # False 면 정책으로 고정된 값 (화면에 규칙만 보여 줌)
    min: Optional[int] = None
    max: Optional[int] = None
    note: str = ""


GROUP_CONSENT, GROUP_EXEC, GROUP_HANDOFF = "수신 동의 규칙", "대표·임원 직함", "영업 인계"

ITEMS: tuple[Item, ...] = (
    # --- 수신 동의 규칙 (FR-100~104·107·108·199) ---------------------------------
    Item("decliner_thank_you", GROUP_CONSENT, "미동의자에게 감사 메일 허용", "bool", True, "FR-100", editable=False,
         note="참석자 전원에게 보냄. 정책으로 고정"),
    Item("decliner_materials", GROUP_CONSENT, "미동의자에게 발표 자료 허용", "bool", True, "FR-100", editable=False,
         note="강사가 동의한 행사만"),
    Item("decliner_survey", GROUP_CONSENT, "미동의자에게 설문 허용", "bool", True, "FR-100", editable=False),
    Item("decliner_answer", GROUP_CONSENT, "미동의자 질문 답변", "bool", True, "FR-101·199",
         note="켜짐: 질문을 남긴 참석 미동의자에게 서비스 소개 없이 답변 메일"),
    Item("decliner_answer_max_articles", GROUP_CONSENT, "답변 메일에 넣는 관련 글 최대", "int", 1, "FR-102", editable=False,
         note="직접 관련 글 최대 1편, 홍보 내용 금지. 정책으로 고정"),
    Item("exclude_absentees", GROUP_CONSENT, "불참자 제외", "bool", True, "FR-104", editable=False,
         note="감사·맞춤·답변 메일 없음. 동의한 불참자는 정기 콘텐츠·뉴스레터는 받음"),
    Item("hold_unconfirmed_consent", GROUP_CONSENT, "동의 미확인 보류", "bool", True, "FR-107", editable=False,
         note="미동의로 보고 '확인 필요'"),
    Item("recheck_before_send", GROUP_CONSENT, "보내기 직전 재확인", "bool", True, "FR-108", editable=False,
         note="동의·거부·참석·이메일을 다시 확인"),
    # --- 대표·임원 직함 (FR-113·132) -------------------------------------------
    Item("exec_titles", GROUP_EXEC, "대표·임원 직함", "list", ["대표", "대표이사", "CEO", "부사장", "전무", "상무", "CTO"],
         "FR-113·132", note="이 직함이면 한 통씩 확인하고, 영업 인계에서 결정권자로 봄"),
    # --- 영업 인계 (FR-137) -----------------------------------------------------
    Item("handoff_due_days", GROUP_HANDOFF, "바로 인계 기한 (행사일 + 영업일)", "int", 2, "FR-137", min=1, max=5,
         note="연락 희망·직접 요청·결정권자 재참석은 바로 넘기고, 이 기한까지 연락을 시작하지 않으면 놓친 고객"),
)
BY_KEY = {i.key: i for i in ITEMS}
# 이 값을 실제로 읽는 코드가 연결된 항목. 여기 없는 바꿀 수 있는 항목은 화면에서 '준비 중'으로 흐리게 막는다.
# 연결은 각 코드 주인이 hooks.py 의 함수를 불러서 한다 (이 브랜치는 남의 코드를 고치지 않는다).
APPLIED_KEYS: frozenset = frozenset({
    "exec_titles", "handoff_due_days",   # 영업 인계 규칙(sales-lead)이 get_value 로 읽는다
    "decliner_answer",                   # install.py 가 개별 메일 만들 때 hooks.answer_enabled 로 읽는다 (main.py 시작 시 설치)
})
GROUPS = tuple(dict.fromkeys(i.group for i in ITEMS))


def _forget_cache(key: str) -> None:
    """임원 직함을 기억해 둔 입구(titles)를 비워 바꾼 값이 바로 반영되게 한다."""
    if key == "exec_titles":
        from app.modules.consent import titles
        titles.invalidate()


class CriteriaError(ValueError):
    """값이 형식·범위에 맞지 않거나 항목끼리 어긋날 때."""


# ---------------------------------------------------------------- 값 검사
def _int(item: Item, v: Any) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise CriteriaError("숫자(정수)여야 합니다")
    if (item.min is not None and v < item.min) or (item.max is not None and v > item.max):
        raise CriteriaError(f"{item.min}~{item.max} 사이여야 합니다")
    return v


def _list(v: Any) -> list:
    if not isinstance(v, list) or not v or not all(isinstance(x, str) and x.strip() for x in v):
        raise CriteriaError("직함을 한 개 이상 적어 주십시오")
    out = list(dict.fromkeys(x.strip() for x in v))
    return out


def validate_value(key: str, value: Any) -> Any:
    item = BY_KEY.get(key)
    if item is None:
        raise CriteriaError(f"알 수 없는 연락 기준 항목: {key}")
    if not item.editable:
        raise CriteriaError(f"'{item.label}'은(는) 정책으로 고정된 값이라 바꿀 수 없습니다")
    if item.type == "bool":
        if not isinstance(value, bool):
            raise CriteriaError("켜짐/꺼짐(true/false)이어야 합니다")
        return value
    if item.type == "int":
        return _int(item, value)
    if item.type == "list":
        return _list(value)
    raise CriteriaError("지원하지 않는 항목 형식")


def validate_set(values: dict) -> None:
    """항목끼리의 관계 검사 자리. 지금 내 항목끼리는 서로 묶인 값이 없다."""
    return None


# ---------------------------------------------------------------- 읽기
def current_values(db: Session) -> dict:
    vals = {i.key: i.default for i in ITEMS}
    for row in db.scalars(select(ContactCriterion)):
        if row.key in vals:
            vals[row.key] = row.value
    return vals


def get_value(db: Session, key: str) -> Any:
    """다른 규칙이 연락 기준을 읽는 입구 (예: 영업 규칙이 임원 직함을 읽을 때)."""
    if key not in BY_KEY:
        raise KeyError(key)
    row = db.get(ContactCriterion, key)
    return row.value if row else BY_KEY[key].default


def _source(i: Item) -> Optional[str]:
    """화면에 붙이는 출처 표시. 지금은 전부 내 항목이라 표시하지 않는다."""
    return None if i.owner == OWNER_CONSENT else f"{i.owner} 요구사항 ({i.fr})"


def describe(db: Session) -> dict:
    vals = current_values(db)
    changed = {r.key: r for r in db.scalars(select(ContactCriterion))}
    pending = {}
    for r in db.scalars(select(ContactCriteriaRequest).where(ContactCriteriaRequest.status == "pending")):
        pending[r.key] = pending.get(r.key, 0) + 1
    groups = []
    for g in GROUPS:
        groups.append({"group": g, "items": [{
            "key": i.key, "label": i.label, "type": i.type, "value": vals[i.key], "default": i.default,
            "changed": i.key in changed, "fr": i.fr, "owner": i.owner, "editable": i.editable, "note": i.note,
            "min": i.min, "max": i.max,
            "source": _source(i),
            "updated_by": changed[i.key].updated_by if i.key in changed else None,
            "updated_at": changed[i.key].updated_at.isoformat() if i.key in changed else None,
            "applied": i.key in APPLIED_KEYS, "pending_requests": pending.get(i.key, 0)} for i in ITEMS if i.group == g]})
    return {"groups": groups, "applies_from": "바꾼 뒤 새로 만드는 초안부터. 이미 승인 요청·승인된 메일은 그대로, 수신 동의는 보내기 직전에 다시 확인"}


# ---------------------------------------------------------------- 쓰기
def _need_reason(reason: Optional[str]) -> str:
    if not reason or not reason.strip():
        raise CriteriaError("바꾸는 이유를 적어 주십시오")
    return reason.strip()


def change(db: Session, key: str, value: Any, reason: Optional[str], actor: str, role: str, *,
           action: str = "change", requested_by: Optional[str] = None) -> dict:
    reason = _need_reason(reason)
    new = validate_value(key, value)
    old = get_value(db, key)
    trial = {**current_values(db), key: new}
    validate_set(trial)
    if new == old:
        raise CriteriaError("지금 값과 같습니다")
    row = db.get(ContactCriterion, key)
    if new == BY_KEY[key].default:
        if row:
            db.delete(row)
    elif row:
        row.value, row.updated_by, row.updated_at = new, actor, datetime.now(timezone.utc)
    else:
        db.add(ContactCriterion(key=key, value=new, updated_by=actor))
    db.add(ContactCriteriaHistory(key=key, old_value=old, new_value=new, action=action, reason=reason, actor=actor,
                                  actor_role=role, requested_by=requested_by))
    db.commit()
    _forget_cache(key)
    return {"key": key, "old": old, "new": new}


def reset(db: Session, key: str, reason: Optional[str], actor: str, role: str) -> dict:
    """항목마다 '처음 값으로 되돌리기'."""
    item = BY_KEY.get(key)
    if item is None:
        raise CriteriaError(f"알 수 없는 연락 기준 항목: {key}")
    if not item.editable:
        raise CriteriaError(f"'{item.label}'은(는) 고정된 값입니다")
    row = db.get(ContactCriterion, key)
    if row is None:
        raise CriteriaError("이미 처음 값입니다")
    reason = _need_reason(reason)
    new, old = item.default, row.value
    validate_set({**current_values(db), key: new})
    db.delete(row)
    db.add(ContactCriteriaHistory(key=key, old_value=old, new_value=new, action="reset", reason=reason, actor=actor,
                                  actor_role=role))
    db.commit()
    _forget_cache(key)
    return {"key": key, "old": old, "new": new}


def history(db: Session, key: Optional[str] = None, limit: int = 100) -> list:
    stmt = select(ContactCriteriaHistory).order_by(ContactCriteriaHistory.id.desc()).limit(limit)
    if key:
        stmt = stmt.where(ContactCriteriaHistory.key == key)
    rows = list(db.scalars(stmt))
    names = _names(db)
    return [{"id": h.id, "key": h.key, "label": BY_KEY[h.key].label if h.key in BY_KEY else h.key, "action": h.action,
             "old_value": h.old_value, "new_value": h.new_value, "reason": h.reason, "actor": h.actor,
             "actor_name": names.get(h.actor, h.actor), "actor_role": h.actor_role, "requested_by": h.requested_by,
             "requested_by_name": names.get(h.requested_by, h.requested_by) if h.requested_by else None,
             "changed_at": h.changed_at.isoformat()}
            for h in rows]


# ---------------------------------------------------------------- 매니저 변경 요청
def request_change(db: Session, key: str, value: Any, reason: Optional[str], actor: str) -> ContactCriteriaRequest:
    reason = _need_reason(reason)
    new = validate_value(key, value)
    validate_set({**current_values(db), key: new})
    if new == get_value(db, key):
        raise CriteriaError("지금 값과 같습니다")
    req = ContactCriteriaRequest(key=key, proposed_value=new, reason=reason, requested_by=actor)
    db.add(req)
    db.commit()
    return req


def _names(db: Session) -> dict:
    """로그인 아이디 → 화면에 보일 이름. 계정 표가 없거나 못 읽으면 아이디 그대로."""
    try:
        from app.security.models import UserAccount
        return {u.login_id: u.display_name for u in db.scalars(select(UserAccount))}
    except Exception:  # noqa: BLE001 - 이름은 보조 정보라 화면을 막지 않는다
        db.rollback()
        return {}


def _req_dict(r: ContactCriteriaRequest, names: Optional[dict] = None, current: Optional[dict] = None) -> dict:
    names = names or {}
    return {"id": r.id, "key": r.key, "label": BY_KEY[r.key].label if r.key in BY_KEY else r.key,
            "current_value": (current or {}).get(r.key),
            "proposed_value": r.proposed_value, "reason": r.reason, "requested_by": r.requested_by,
            "requested_by_name": names.get(r.requested_by, r.requested_by), "status": r.status,
            "decided_by": r.decided_by, "decided_by_name": names.get(r.decided_by, r.decided_by) if r.decided_by else None,
            "decision_note": r.decision_note, "created_at": r.created_at.isoformat(),
            "decided_at": r.decided_at.isoformat() if r.decided_at else None}


def list_requests(db: Session, status: Optional[str] = None, requested_by: Optional[str] = None) -> dict:
    """status 로 거르고, requested_by 를 주면 그 사람이 보낸 요청만 (매니저의 '내 변경 요청')."""
    stmt = select(ContactCriteriaRequest).order_by(ContactCriteriaRequest.id.desc())
    if status:
        stmt = stmt.where(ContactCriteriaRequest.status == status)
    if requested_by:
        stmt = stmt.where(ContactCriteriaRequest.requested_by == requested_by)
    rows = list(db.scalars(stmt))
    pending = db.scalars(select(ContactCriteriaRequest).where(ContactCriteriaRequest.status == "pending")).all()
    names, cur = _names(db), current_values(db)
    return {"pending_count": len(pending), "requests": [_req_dict(r, names, cur) for r in rows]}


RESULT_ALERT_DAYS = 7


def recent_results(db: Session, now: Optional[datetime] = None) -> int:
    """매니저 상단 알림 '연락 기준 요청 결과': 최근 7일 안에 적용·반려된 요청 수.
    알림에는 읽음 기록이 없어(저장 구조를 바꾸지 않음) 처리된 뒤 7일이 지나면 사라진다."""
    from datetime import timedelta
    since = (now or datetime.now(timezone.utc)) - timedelta(days=RESULT_ALERT_DAYS)
    return len(db.scalars(select(ContactCriteriaRequest.id).where(
        ContactCriteriaRequest.status != "pending", ContactCriteriaRequest.decided_at >= since)).all())


def decide_request(db: Session, request_id: int, apply: bool, actor: str, role: str, note: Optional[str] = None) -> dict:
    r = db.get(ContactCriteriaRequest, request_id)
    if r is None:
        raise LookupError("변경 요청을 찾을 수 없습니다")
    if r.status != "pending":
        raise CriteriaError("이미 처리된 요청입니다")
    note = note.strip() if note and note.strip() else None
    if apply:
        # 요청한 값은 본부장이 적용하므로 이유에는 요청 이유를 그대로 쓰고, 이력에 요청자를 남긴다
        change(db, r.key, r.proposed_value, r.reason, actor, role, action="request_applied", requested_by=r.requested_by)
        r = db.get(ContactCriteriaRequest, request_id)
    else:
        # 반려는 이유를 꼭 받고, 값은 그대로지만 변경 이력에도 남긴다 (지금 값 → 요청 값, 이유 = 반려 이유)
        if note is None:
            raise CriteriaError("반려 이유를 적어 주십시오")
        db.add(ContactCriteriaHistory(key=r.key, old_value=get_value(db, r.key), new_value=r.proposed_value,
                                      action="request_rejected", reason=note, actor=actor, actor_role=role,
                                      requested_by=r.requested_by))
    r.status, r.decided_by, r.decision_note = ("applied" if apply else "rejected"), actor, note
    r.decided_at = datetime.now(timezone.utc)
    db.commit()
    return _req_dict(r, _names(db), current_values(db))
