"""영업 인계 판정 — C(한지원) 규칙 (FR-126~129·131~138, 2026-12-02 결정).

김선화(B)의 임시 규칙 sales_rules.py 와 같은 입력·출력(evaluate → LeadDecision)을 쓰고,
sales/service.py 는 이 모듈을 쓴다. 기준값은 data/reference/sales_lead_rules.json.

- 바로 인계(자동, 버튼 없음): 직접 요청(1순위) · 연락 희망(2순위) · 결정권자 재참석(4순위)
- 영업 후보(영업팀이 '맡기'를 눌러야 인계): 도입 의향(3순위) · 구체적 질문 · 임원 첫 참석 · 재참석(5순위)
- 여러 조건에 걸리면 가장 높은 순위 하나. 근거는 모두 남긴다.
"""
from __future__ import annotations

import app.core.config as config  # noqa: F401  (ROOT·ai 패키지 경로)

import json
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from app.core.config import ROOT
from app.modules.communications.schedule import is_business_day

_RULES = json.loads((ROOT / "data" / "reference" / "sales_lead_rules.json").read_text(encoding="utf-8"))
RULES_VERSION = _RULES["version"]
EXEC_TITLES = set(_RULES["exec_titles"])
DIRECT_REQUEST_WORDS = tuple(_RULES["direct_request_words"])
RANKS: dict[str, int] = _RULES["ranks"]
HANDED = set(_RULES["handed"])
LOWEST_RANK = max(RANKS.values())
HANDED_DUE_DAYS: int = _RULES["handed_due_business_days"]


@dataclass
class LeadDecision:
    """sales_rules.LeadDecision 과 같은 모양 + stage·rank.

    is_lead 는 '바로 인계'일 때만 True — 기존 build_handoffs 는 이것만 인계 목록에 넣는다.
    영업 후보는 stage='candidate' 로 돌려주고 인계 목록에는 넣지 않는다 (영업팀이 맡기를 누르면 그때 넣음).
    """
    is_lead: bool
    lead_types: list[str] = field(default_factory=list)
    priority: str = ""
    due_date: Optional[date] = None
    reasons: list[str] = field(default_factory=list)
    stage: Optional[str] = None            # 'handed' | 'candidate' | None
    rank: Optional[int] = None


def priority_label(rank: int) -> str:
    return f"{rank}순위"


def rank_of(priority: Optional[str]) -> int:
    """'1순위' → 1. 예전 임시 규칙 값(high/medium)이나 빈 값은 맨 뒤로."""
    try:
        return int(str(priority).removesuffix("순위"))
    except ValueError:
        return LOWEST_RANK + 1


def add_business_days(d: date, n: int) -> date:
    while n > 0:
        d = date.fromordinal(d.toordinal() + 1)
        if is_business_day(d):
            n -= 1
    return d


def _criterion(db, key: str):
    """FR-105 연락 기준(본부장이 O-11 화면에서 바꾸는 값)을 읽는다.
    연락 기준 모듈(feature/consent-policy)이 아직 없거나 db 가 없거나 그 항목이 없으면 None → 기준 파일 값."""
    if db is None:
        return None
    try:
        from app.modules.consent import criteria  # consent 브랜치가 합쳐진 뒤에만 있음
    except ImportError:
        return None
    if key not in getattr(criteria, "BY_KEY", {key: None}):
        return None
    return criteria.get_value(db, key)


def exec_titles(db=None) -> set[str]:
    """임원 직함 목록 (연락 기준 "exec_titles")."""
    v = _criterion(db, "exec_titles")
    return EXEC_TITLES if v is None else {str(t).strip() for t in v}


def handed_due_days(db=None) -> int:
    """바로 인계 건 기한 = 행사일 + 영업일 N일 (FR-137, 연락 기준 "handoff_due_days", 단위 영업일)."""
    v = _criterion(db, "handoff_due_days")
    return HANDED_DUE_DAYS if v is None else int(v)


def is_exec(job_title: Optional[str], titles: Optional[set[str]] = None) -> bool:
    return (job_title or "").strip() in (EXEC_TITLES if titles is None else titles)


def evaluate(*, event_date: date, job_title: Optional[str], has_question: bool, adoption: dict,
             survey: Optional[dict], previous_events: list[str], contacts: list[dict],
             exec_titles: Optional[set[str]] = None, due_days: Optional[int] = None) -> LeadDecision:
    """참석한 참가자 한 명의 한 행사 기록을 판정한다. previous_events 는 이 행사 전에 실제로 참석한 행사.
    exec_titles·due_days 는 exec_titles(db)·handed_due_days(db) 로 읽은 연락 기준 값 (없으면 기준 파일 값)."""
    hits: list[tuple[str, str]] = []                      # (조건, 근거)
    direct = [c for c in contacts if any(w in (c.get("memo") or "") for w in DIRECT_REQUEST_WORDS)]
    if direct:
        hits.append(("직접 요청", f"{direct[0].get('source', '연락 기록')}: {direct[0]['memo']} (FR-127)"))
    if survey and survey.get("contact_requested"):
        hits.append(("연락 희망", "설문 Q7 연락 희망 (FR-128)"))
    if survey and survey.get("adoption_intent") in _RULES["adoption_values"]:
        label = "예" if survey["adoption_intent"] == "yes" else "검토 중"
        hits.append(("도입 의향", f"설문 Q6 {label} (FR-129)"))
    exec_ = is_exec(job_title, exec_titles)
    times = len(previous_events) + 1                       # 이번 행사 포함 실제 참석 횟수
    if exec_ and previous_events:
        hits.append(("결정권자 재참석", f"{job_title} · 실제 참석 {times}회 ({', '.join(previous_events)} 외) (FR-133)"))
    elif exec_:
        hits.append(("임원 첫 참석", f"{job_title} · 첫 참석 (FR-132, 요구사항 밖 추가)"))
    elif previous_events:
        hits.append(("재참석", f"실제 참석 {times}회 ({', '.join(previous_events)} 외) (FR-131, 요구사항 밖 추가)"))
    # FR-130 구체적 질문 판정은 B(김선화)의 도입 의도 신호를 그대로 쓴다
    if has_question and adoption.get("level") in ("planning", "strong") and any("사전 질문" in r for r in adoption.get("reasons", [])):
        hits.append(("구체적 질문", "도입 방법·범위·비용을 묻는 사전 질문 (FR-130)"))

    if not hits:
        return LeadDecision(False)
    rank = min(RANKS[t] for t, _ in hits)
    handed = any(t in HANDED for t, _ in hits)
    hits.sort(key=lambda h: RANKS[h[0]])
    due = add_business_days(event_date, HANDED_DUE_DAYS if due_days is None else due_days) if handed else None
    return LeadDecision(is_lead=handed, lead_types=[t for t, _ in hits], priority=priority_label(rank), due_date=due,
                        reasons=[r for _, r in hits], stage="handed" if handed else "candidate", rank=rank)


MANUAL_TYPE = "매니저 판단"
KEPT_REASON_PREFIXES = ("매니저 판단", "영업팀이 맡음")


def keep_handover(h, dec: LeadDecision) -> None:
    """이미 넘어간 건을 다시 판정할 때: 사람이 넘긴 표시(매니저 판단·영업팀이 맡음)와 처음 정한 기한은 지우지 않는다.
    새 조건이 생겼으면 근거와 순위는 새 판정을 더한다 (더 높은 순위로)."""
    old_basis = ((h.packet or {}).get("인계 근거") or [])
    kept = [r for r in old_basis if r.startswith(KEPT_REASON_PREFIXES)]
    if MANUAL_TYPE in (h.lead_types or []) and MANUAL_TYPE not in dec.lead_types:
        dec.lead_types = [MANUAL_TYPE] + dec.lead_types
    dec.reasons = kept + [r for r in dec.reasons if r not in kept]
    dec.rank = min(dec.rank or LOWEST_RANK, rank_of(h.priority))
    dec.priority = priority_label(dec.rank)
    if h.due_date:
        dec.due_date = h.due_date
