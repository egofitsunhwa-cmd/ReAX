"""누적 프로필의 근거 검증 (설계서 §5.4 '원문 및 기록 ID 검증', NFR-014).

- 근거의 record_id 가 이 참가자의 실제 기록이어야 한다 (행사 ID도 일치).
- quote 는 그 기록의 원문(사전 질문 또는 설문 Q5)에 들어 있어야 한다.
검증에 실패한 근거는 제거하고 사유를 돌려준다. 근거가 모두 사라진 관심사는 호출한 쪽이 '미확정'으로 처리한다.
"""
from __future__ import annotations

from ai.context.reference import Reference, normalize_text
from ai.schemas.interest import ParticipantContext
from ai.schemas.profile import Evidence


def record_index(records: list[ParticipantContext]) -> dict[str, tuple[str, str, str]]:
    """record_id → (kind, event_id, 원문). 질문은 신청 기록 ID, 설문은 response_id."""
    idx: dict[str, tuple[str, str, str]] = {}
    for r in records:
        if r.pre_event_question:
            idx[question_record_id(r)] = ("question", r.event_id, r.pre_event_question)
        if r.survey and r.survey.desired_topic:
            idx[r.survey.response_id] = ("survey", r.event_id, r.survey.desired_topic)
    return idx


def question_record_id(r: ParticipantContext) -> str:
    return r.participation_id or f"Q:{r.event_id}:{r.participant_id}"


def check_evidence(evidence: list[Evidence], idx: dict[str, tuple[str, str, str]]) -> tuple[list[Evidence], list[str]]:
    ok: list[Evidence] = []
    issues: list[str] = []
    seen: set[tuple[str, str]] = set()
    for e in evidence:
        found = idx.get(e.record_id)
        if not found or found[0] != e.kind or found[1] != e.event_id:
            issues.append(f"근거 기록 {e.record_id} 이(가) 이 참가자의 {e.event_id} 기록과 맞지 않아 제외")
            continue
        if normalize_text(e.quote) not in normalize_text(found[2]):
            issues.append(f"근거 {e.record_id} 의 인용 구절이 원문에 없어 제외")
            continue
        key = (e.record_id, e.kind)
        if key in seen:                       # 같은 기록 재처리는 중복 집계하지 않는다
            continue
        seen.add(key)
        ok.append(e)
    return ok, issues


def valid_topic(topic: str, ref: Reference) -> bool:
    return topic in ref.topics
