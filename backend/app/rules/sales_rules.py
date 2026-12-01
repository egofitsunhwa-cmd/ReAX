"""영업 인계 대상 판정 — 임시 규칙 (C 담당 FR-126~138과 합의 전).

B가 만든 신호(사전 질문의 도입 의도 FR-130, 설문 Q6 FR-129)와 설문 Q7, 직함, 과거 연락 기록으로
인계 후보·우선순위·기한을 정한다. C의 규칙이 확정되면 evaluate() 만 교체한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

RULES_VERSION = "provisional-B-2026-12-01"
EXEC_TITLES = {"대표", "대표이사", "CEO", "부사장", "전무", "상무", "CTO"}
DIRECT_REQUEST_WORDS = ("견적", "소개서", "임원을 연결", "미팅")


@dataclass
class LeadDecision:
    is_lead: bool
    lead_types: list[str] = field(default_factory=list)
    priority: str = "medium"
    due_date: Optional[date] = None
    reasons: list[str] = field(default_factory=list)


def add_business_days(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def evaluate(*, event_date: date, job_title: Optional[str], has_question: bool, adoption: dict,
             survey: Optional[dict], previous_events: list[str], contacts: list[dict]) -> LeadDecision:
    types, reasons = [], []
    if survey and survey.get("contact_requested"):
        types.append("연락 희망"); reasons.append("설문 Q7 연락 희망 (FR-128)")
    if survey and survey.get("adoption_intent") in ("yes", "considering"):
        types.append("도입 의향"); reasons.append(f"설문 Q6 {'예' if survey['adoption_intent'] == 'yes' else '검토 중'} (FR-129)")
    if has_question and adoption.get("level") in ("planning", "strong") and any("사전 질문" in r for r in adoption.get("reasons", [])):
        types.append("구체적 질문"); reasons.append("도입 방법·범위·비용을 묻는 사전 질문 (FR-130)")
    direct = [c for c in contacts if any(w in (c.get("memo") or "") for w in DIRECT_REQUEST_WORDS)]
    if direct:
        types.append("직접 요청"); reasons.append(f"과거 연락 기록: {direct[0]['memo']} (FR-127)")
    is_exec = (job_title or "") in EXEC_TITLES
    if is_exec and previous_events:
        types.append("의사결정권자 재참석"); reasons.append(f"{job_title} · 이전 참석 {len(previous_events)}회 (FR-133)")
    if is_exec and types and "대표·임원" not in types:
        types.append("대표·임원"); reasons.append(f"직함 {job_title} (FR-132)")

    if not types:
        return LeadDecision(False)
    high = {"연락 희망", "직접 요청", "의사결정권자 재참석"} & set(types) or (survey or {}).get("adoption_intent") == "yes"
    priority = "high" if high else "medium"
    # 기한(임시): 높음 = 행사 후 3영업일, 보통 = 7일 (FR-069·070·137 기준은 C가 확정)
    due = add_business_days(event_date, 3) if priority == "high" else event_date + timedelta(days=7)
    return LeadDecision(True, types, priority, due, reasons)
