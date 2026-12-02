"""참가자 누적 관심사 프로필 (설계서 §04·§05).

흐름: 참가자의 모든 행사 기록 → 기록마다 InterestAgent(캐시 → 규칙 → 필요할 때만 LLM)로 질문 의미 분류
      → 코드가 근거 검증·중복 제거·주제별 집계 → 판단 정책(직접 근거 우선, 반복성·최근성 보조) 적용.

LLM이 하는 일: 질문의 의미·목적 파악(InterestAgent 안). 코드가 하는 일: 기록 ID·원문 검증, 횟수·날짜 간격 계산,
우선순위와 검토 필요 판단. 관심 점수는 만들지 않고 기록 수와 근거 유형만 낸다 (§4.3).
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Optional

from ai.agents.interest_agent import InterestAgent
from ai.context.reference import Reference, normalize_text
from ai.schemas.interest import InterestResult, ParticipantContext, UNCLASSIFIED
from ai.schemas.profile import (AdoptionIntent, ContactRequest, Engagement, Evidence, InterestEntry, InterestProfile,
                                UnresolvedQuestion)
from ai.validators.profile_validator import check_evidence, question_record_id, record_index

INTENT_LABEL = {"yes": "예", "considering": "검토 중", "no": "아니오"}
DIRECT_SOURCES = {"pre_question", "known_question"}


def _topic_id(ref: Reference, topic: str) -> str:
    return ref.topics[topic].get("id", topic)


def _specificity(quotes: list[str], ref: Reference) -> str:
    if not quotes:
        return "unknown"
    text = normalize_text(" ".join(quotes))
    return "specific" if any(normalize_text(m) in text for m in ref.specificity_markers) else "general"


def apply_manual_edit(profile: InterestProfile, ref: Reference, topic: str, editor: str,
                      note: Optional[str] = None) -> InterestProfile:
    """담당자가 정한 관심사를 핵심 관심사로 올린다 (FR-043). AI 분류와 근거는 지우지 않고 그대로 둔다.
    재분석을 해도 담당자 수정은 유지된다."""
    if topic not in ref.topics:
        return profile
    entry = next((e for e in profile.interests if e.topic == topic), None)
    if entry is None:
        entry = InterestEntry(interest_id=_topic_id(ref, topic), topic=topic, role="primary", evidence_type="explicit")
        profile.interests.append(entry)
    entry.manually_set, entry.edited_by, entry.edit_note = True, editor, note
    entry.evidence_type = "explicit"
    entry.requires_review, entry.review_reasons = False, []
    for e in profile.interests:
        e.role = "primary" if e is entry else "secondary"
    profile.interests.sort(key=lambda e: e.role != "primary")
    profile.review_reasons = [r for r in profile.review_reasons if r != "확정된 관심사 없음"]
    profile.requires_review = bool(profile.review_reasons) or any(e.requires_review for e in profile.interests)
    return profile


ANALYSIS_VERSION = "1"   # 분석 규칙·프롬프트가 바뀌면 올려서 저장된 프로필을 다시 분석하게 한다


def input_fingerprint(records: list[ParticipantContext], ref: Reference) -> str:
    """프로필 입력(질문·설문·참석·직함·행사)과 분류 사전 버전의 지문. 같으면 다시 분석하지 않는다."""
    rows = []
    for r in sorted(records, key=lambda r: (r.event_date, r.event_id)):
        s = r.survey
        rows.append([r.event_id, r.participation_id, r.event_type, r.job_title, r.attended, r.pre_event_question,
                     [s.response_id, s.desired_topic, s.adoption_intent, s.contact_requested] if s else None])
    raw = json.dumps([ANALYSIS_VERSION, ref.dictionary_version, rows], ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode()).hexdigest()


def build_profile(records: list[ParticipantContext], agent: InterestAgent) -> InterestProfile:
    ref = agent.ref
    records = sorted(records, key=lambda r: r.event_date)
    pid = records[0].participant_id
    idx = record_index(records)

    results: dict[str, InterestResult] = {}
    cand: dict[str, dict] = defaultdict(lambda: {"q": [], "s": [], "inferred": [], "weak": False, "specific": [],
                                                  "purpose": []})
    unresolved: list[UnresolvedQuestion] = []
    new_topics: list[str] = []
    for rec in records:
        res = agent.run(rec)
        results[rec.event_id] = res
        if res.new_topic_suggestion and res.new_topic_suggestion not in new_topics:
            new_topics.append(res.new_topic_suggestion)
        got_question = False
        for tag in res.tags:
            c = cand[tag.topic]
            if tag.source in DIRECT_SOURCES and rec.pre_event_question:
                got_question = True
                c["q"].append(Evidence(record_id=question_record_id(rec), kind="question", event_id=rec.event_id,
                                       quote=rec.pre_event_question, record_date=rec.event_date))
                c["weak"] |= tag.inferred                      # 규칙 신뢰도 낮음·LLM 추정 → 직접 표현으로 단정하지 않음
                if res.specific_interest and tag.topic == res.primary_topic:
                    c["specific"].append(res.specific_interest)
                    c["purpose"].append(res.purpose)
            elif tag.source != "survey_q5":
                c["inferred"].append(f"{tag.evidence} ({rec.event_id})")
        for tag in res.survey_tags:          # 설문 Q5는 같은 주제의 질문과 합쳐지지 않게 따로 집계한다
            if rec.survey and rec.survey.desired_topic and tag.topic in ref.topics:
                c = cand[tag.topic]
                c["s"].append(Evidence(record_id=rec.survey.response_id, kind="survey", event_id=rec.event_id,
                                       quote=rec.survey.desired_topic, record_date=rec.event_date))
                c["weak"] |= tag.inferred
        if rec.pre_event_question and not got_question:
            unresolved.append(UnresolvedQuestion(record_id=question_record_id(rec), event_id=rec.event_id,
                                                 quote=rec.pre_event_question,
                                                 reason="; ".join(res.review_reasons) or "분류 기준에 맞는 관심사를 찾지 못함"))

    entries: list[InterestEntry] = []
    for topic, c in cand.items():
        if topic == UNCLASSIFIED or topic not in ref.topics:
            continue
        q_ev, issues_q = check_evidence(c["q"], idx)
        s_ev, issues_s = check_evidence(c["s"], idx)
        issues = issues_q + issues_s
        direct = bool(q_ev or s_ev)
        if not direct and not c["inferred"]:
            continue                                            # 근거가 모두 검증에서 빠짐 → 관심사로 쓰지 않음
        ev = sorted(q_ev + s_ev, key=lambda e: (e.record_date, e.kind))
        dates = [e.record_date for e in ev]
        q_events = {e.event_id for e in q_ev}
        reasons = list(issues)
        if not direct:
            etype = "inferred"                                  # 직접 근거 없음: 추정으로 표시만 하고 검토 대상은 아님 (§4.2)
        elif c["weak"]:
            etype = "inferred"
            reasons.append("분류 신뢰도가 낮아 추정으로 표시")
        else:
            etype = "explicit"
        attended_related = sum(1 for r in records if r.attended and topic in ref.event_type_topics.get(r.event_type, []))
        entries.append(InterestEntry(
            interest_id=_topic_id(ref, topic), topic=topic, role="secondary",
            specific_interest=next((s for s in c["specific"] if s), None) or (q_ev[0].quote if q_ev else None),
            purpose=next((p for p in c["purpose"] if p), None), evidence_type=etype, evidence=ev,
            question_record_count=len(q_ev), distinct_question_events=len(q_events), survey_count=len(s_ev),
            repeated_records=len(q_events) >= 2,
            first_record_date=min(dates) if dates else None, last_record_date=max(dates) if dates else None,
            span_days=(max(dates) - min(dates)).days if dates else None,
            specificity=_specificity([e.quote for e in q_ev], ref), related_event_attended=attended_related,
            inferred_basis=c["inferred"][:3], requires_review=bool(reasons), review_reasons=reasons))

    # 우선순위: 직접 근거(질문 > 설문) → 질문이 나온 서로 다른 행사 수 → 최근성. 추정만 있는 것은 뒤로.
    # FR-040 '참석 빈도': 같은 조건이면 그 관심사와 연결된 유형의 행사에 더 많이 참석한 쪽을 앞에 둔다.
    def key(e: InterestEntry):
        return (e.evidence_type != "explicit", -(e.question_record_count > 0), -e.distinct_question_events,
                -e.survey_count, -e.related_event_attended,
                -(e.last_record_date.toordinal() if e.last_record_date else 0))

    entries.sort(key=key)
    review: list[str] = []
    if entries:
        entries[0].role = "primary"
        if len(entries) > 1 and key(entries[0]) == key(entries[1]) and entries[0].evidence_type == "explicit":
            for e in entries[:2]:
                e.requires_review = True
                e.review_reasons.append("핵심 관심사 후보가 동률 → 담당자 확인")
            review.append("핵심 관심사 동률")
    else:
        review.append("확정된 관심사 없음")
    if unresolved:
        review.append(f"분류하지 못한 질문 {len(unresolved)}건")
    needs_answer = sorted(ev for ev, r in results.items()
                          if r.recommendation.answer_status == "담당자 답변 필요" and any(t.source in DIRECT_SOURCES for t in r.tags))
    if needs_answer:
        review.append(f"담당자 답변이 필요한 질문 {len(needs_answer)}건 ({', '.join(needs_answer)})")

    attended = sum(1 for r in records if r.attended is True)
    last_survey = next((r for r in reversed(records) if r.survey and r.survey.adoption_intent), None)
    last_contact = next((r for r in reversed(records) if r.survey and r.survey.contact_requested is not None), None)
    engines = sorted({r.engine for r in results.values()})
    llm_failed = any(r.llm_failed for r in results.values())
    if llm_failed:
        review.append("LLM 분석을 사용하지 못한 기록이 있어 규칙 결과만 반영됨")
    review += [f"{e.topic}: {m}" for e in entries for m in e.review_reasons if e.requires_review][:5]
    return InterestProfile(
        participant_id=pid, taxonomy_version=ref.dictionary_version, interests=entries, unresolved=unresolved,
        new_topic_candidates=new_topics,
        engagement=Engagement(registrations=len(records), attended=attended,
                              attendance_unknown=sum(1 for r in records if r.attended is None)),
        adoption_intent=AdoptionIntent(
            status=INTENT_LABEL[last_survey.survey.adoption_intent], source_event_id=last_survey.event_id,
            record_id=last_survey.survey.response_id, record_date=last_survey.event_date) if last_survey else AdoptionIntent(),
        contact_requested=ContactRequest(
            requested=last_contact.survey.contact_requested, source_event_id=last_contact.event_id,
            record_id=last_contact.survey.response_id) if last_contact else ContactRequest(),
        engines=engines, needs_answer_events=needs_answer, llm_failed=llm_failed, requires_review=bool(review) or any(e.requires_review for e in entries),
        review_reasons=review)
