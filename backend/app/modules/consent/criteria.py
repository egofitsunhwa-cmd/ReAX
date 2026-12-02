"""연락 기준 정의 · 값 검사 · 저장 (FR-105).

한 화면(O-11)에 모으는 값 전부를 여기서 정한다. 항목마다 담당(owner)과 요구사항 번호(fr)를 달아 두어
'김선화 요구사항 (FR-번호)'처럼 화면에 그대로 표시할 수 있다. 값은 바꾼 뒤 새로 만드는 초안부터 적용된다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.communications import schedule
from app.modules.consent import runtime
from app.modules.consent.models import ContactCriteriaHistory, ContactCriteriaRequest, ContactCriterion

OWNER_CONSENT = "한지원"
OWNER_KIM = "김선화"
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
WEEKDAYS = ("월", "화", "수", "목", "금")


@dataclass(frozen=True)
class Item:
    key: str
    group: str            # 화면 묶음
    label: str
    type: str             # bool | int | time | list | dates | weekday
    default: Any
    fr: str
    owner: str = OWNER_CONSENT
    editable: bool = True  # False 면 정책으로 고정된 값 (화면에 규칙만 보여 줌)
    min: Optional[int] = None
    max: Optional[int] = None
    note: str = ""


GROUP_CONSENT, GROUP_EXEC, GROUP_HANDOFF = "수신 동의 규칙", "대표·임원 직함", "영업 인계"
GROUP_TIME, GROUP_REPLY = "발송 일정 (김선화 요구사항)", "회신 처리"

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
         note="감사·맞춤·답변 메일 없음. 동의한 불참자는 2주 글·뉴스레터는 받음"),
    Item("hold_unconfirmed_consent", GROUP_CONSENT, "동의 미확인 보류", "bool", True, "FR-107", editable=False,
         note="미동의로 보고 '확인 필요'"),
    Item("recheck_before_send", GROUP_CONSENT, "보내기 직전 재확인", "bool", True, "FR-108", editable=False,
         note="동의·거부·참석·이메일을 다시 확인"),
    # --- 대표·임원 직함 (FR-113·132) -------------------------------------------
    Item("exec_titles", GROUP_EXEC, "대표·임원 직함", "list", ["대표", "대표이사", "CEO", "부사장", "전무", "상무", "CTO"],
         "FR-113·132", note="이 직함이면 한 통씩 확인하고, 영업 인계에서 결정권자로 봄"),
    # --- 영업 인계 (FR-137) -----------------------------------------------------
    Item("handoff_due_days", GROUP_HANDOFF, "연락 희망자 영업 인계 기한(일)", "int", 7, "FR-137", min=1, max=30),
    # --- 김선화 요구사항: 화면에 출처를 표시 -----------------------------------------
    Item("thank_you_send_time", GROUP_TIME, "감사 메일 발송 시각", "time", "09:00", "FR-059", OWNER_KIM),
    Item("custom_target_days", GROUP_TIME, "맞춤 연락 목표(영업일)", "int", 3, "FR-069", OWNER_KIM, min=1, max=14),
    Item("custom_max_days", GROUP_TIME, "맞춤 연락 최대 기한(일)", "int", 7, "FR-070", OWNER_KIM, min=1, max=30),
    Item("business_hours_start", GROUP_TIME, "업무 시작 시각", "time", "09:00", "FR-069", OWNER_KIM),
    Item("business_hours_end", GROUP_TIME, "업무 종료 시각", "time", "18:00", "FR-069", OWNER_KIM),
    Item("holidays", GROUP_TIME, "쉬는 날", "dates", sorted(d.isoformat() for d in schedule.BASE_HOLIDAYS), "FR-069", OWNER_KIM, note="날짜(YYYY-MM-DD) 목록"),
    Item("regular_weekday", GROUP_TIME, "2주 글 기준 요일", "weekday", "월", "FR-076", OWNER_KIM, editable=False,
         note="회차 날짜로 정해져 이 화면에서는 보기만"),
    Item("approval_alert_time", GROUP_TIME, "미승인 알림 시각", "time", "08:30", "FR-063·FR-125", "김선화·한지원 공동",
         note="김선화(FR-063)·한지원(FR-125) 공동"),
    # --- 회신 처리 -----------------------------------------------------------
    Item("reply_business_days", GROUP_REPLY, "회신 처리 기한(영업일)", "int", 1, "FR-201", "노션 담당자 확인 필요", min=1, max=10),
)
BY_KEY = {i.key: i for i in ITEMS}
GROUPS = tuple(dict.fromkeys(i.group for i in ITEMS))


class CriteriaError(ValueError):
    """값이 형식·범위에 맞지 않거나 항목끼리 어긋날 때."""


# ---------------------------------------------------------------- 값 검사
def _time(v: Any) -> str:
    if not isinstance(v, str) or not TIME_RE.match(v):
        raise CriteriaError("시각은 HH:MM 형식이어야 합니다 (예: 09:00)")
    return v


def _int(item: Item, v: Any) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise CriteriaError("숫자(정수)여야 합니다")
    if (item.min is not None and v < item.min) or (item.max is not None and v > item.max):
        raise CriteriaError(f"{item.min}~{item.max} 사이여야 합니다")
    return v


def _list(v: Any) -> list:
    if not isinstance(v, list) or not v or not all(isinstance(x, str) and x.strip() for x in v):
        raise CriteriaError("직함을 한 개 이상 적어 주세요")
    out = list(dict.fromkeys(x.strip() for x in v))
    return out


def _dates(v: Any) -> list:
    if not isinstance(v, list):
        raise CriteriaError("날짜 목록이어야 합니다")
    try:
        return sorted({date.fromisoformat(str(x)).isoformat() for x in v})
    except ValueError:
        raise CriteriaError("날짜는 YYYY-MM-DD 형식이어야 합니다")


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
    if item.type == "time":
        return _time(value)
    if item.type == "list":
        return _list(value)
    if item.type == "dates":
        return _dates(value)
    if item.type == "weekday":
        if value not in WEEKDAYS:
            raise CriteriaError(f"요일은 {'·'.join(WEEKDAYS)} 중 하나여야 합니다")
        return value
    raise CriteriaError("지원하지 않는 항목 형식")


def validate_set(values: dict) -> None:
    """항목끼리의 관계: 시작 < 종료, 목표 기한 ≤ 최대 기한."""
    if values["business_hours_start"] >= values["business_hours_end"]:
        raise CriteriaError("업무 시작 시각은 종료 시각보다 빨라야 합니다")
    if values["custom_target_days"] > values["custom_max_days"]:
        raise CriteriaError("맞춤 연락 목표 기한은 최대 기한보다 길 수 없습니다")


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
    """화면에 붙이는 출처 표시. 내 항목은 표시하지 않고, 김선화 항목은 '김선화 요구사항 (FR-번호)'."""
    if i.owner == OWNER_CONSENT:
        return None
    return f"{i.owner} 요구사항 ({i.fr})" if i.owner == OWNER_KIM else f"{i.fr}: {i.owner}"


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
            "applied": i.key in runtime.APPLIED_KEYS, "pending_requests": pending.get(i.key, 0)} for i in ITEMS if i.group == g]})
    return {"groups": groups, "applies_from": "바꾼 뒤 새로 만드는 초안부터. 이미 승인 요청·승인된 메일은 그대로, 수신 동의는 보내기 직전에 다시 확인"}


# ---------------------------------------------------------------- 쓰기
def _need_reason(reason: Optional[str]) -> str:
    if not reason or not reason.strip():
        raise CriteriaError("바꾸는 이유를 적어 주세요")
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
    runtime.refresh(db)                                   # 바꾼 뒤 새로 만드는 초안부터 적용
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
    runtime.refresh(db)
    return {"key": key, "old": old, "new": new}


def history(db: Session, key: Optional[str] = None, limit: int = 100) -> list:
    stmt = select(ContactCriteriaHistory).order_by(ContactCriteriaHistory.id.desc()).limit(limit)
    if key:
        stmt = stmt.where(ContactCriteriaHistory.key == key)
    return [{"id": h.id, "key": h.key, "label": BY_KEY[h.key].label if h.key in BY_KEY else h.key, "action": h.action,
             "old_value": h.old_value, "new_value": h.new_value, "reason": h.reason, "actor": h.actor,
             "actor_role": h.actor_role, "requested_by": h.requested_by, "changed_at": h.changed_at.isoformat()}
            for h in db.scalars(stmt)]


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


def _req_dict(r: ContactCriteriaRequest) -> dict:
    return {"id": r.id, "key": r.key, "label": BY_KEY[r.key].label if r.key in BY_KEY else r.key,
            "proposed_value": r.proposed_value, "reason": r.reason, "requested_by": r.requested_by, "status": r.status,
            "decided_by": r.decided_by, "decision_note": r.decision_note, "created_at": r.created_at.isoformat(),
            "decided_at": r.decided_at.isoformat() if r.decided_at else None}


def list_requests(db: Session, status: Optional[str] = None) -> dict:
    stmt = select(ContactCriteriaRequest).order_by(ContactCriteriaRequest.id.desc())
    if status:
        stmt = stmt.where(ContactCriteriaRequest.status == status)
    rows = list(db.scalars(stmt))
    pending = db.scalars(select(ContactCriteriaRequest).where(ContactCriteriaRequest.status == "pending")).all()
    return {"pending_count": len(pending), "requests": [_req_dict(r) for r in rows]}


def decide_request(db: Session, request_id: int, apply: bool, actor: str, role: str, note: Optional[str] = None) -> dict:
    r = db.get(ContactCriteriaRequest, request_id)
    if r is None:
        raise LookupError("변경 요청을 찾을 수 없습니다")
    if r.status != "pending":
        raise CriteriaError("이미 처리된 요청입니다")
    if apply:
        # 요청한 값은 본부장이 적용하므로 이유에는 요청 이유를 그대로 쓰고, 이력에 요청자를 남긴다
        change(db, r.key, r.proposed_value, r.reason, actor, role, action="request_applied", requested_by=r.requested_by)
        r = db.get(ContactCriteriaRequest, request_id)
    r.status, r.decided_by, r.decision_note = ("applied" if apply else "rejected"), actor, note
    r.decided_at = datetime.now(timezone.utc)
    db.commit()
    return _req_dict(r)
