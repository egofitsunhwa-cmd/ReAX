"""참가자 누적 관심사 프로필 테스트 (설계서 04 사례 재현, 근거 검증, LLM 실패 처리).  LLM은 가짜로 대체한다."""
from datetime import date
from pathlib import Path

import pytest

from ai.agents.interest_agent import InterestAgent
from ai.agents.profile_builder import build_profile
from ai.context.loader import load_articles
from ai.context.reference import load_reference
from ai.schemas.interest import ParticipantContext, SurveyAnswer
from ai.schemas.profile import Evidence
from ai.validators.profile_validator import check_evidence, record_index

DATA = Path(__file__).resolve().parents[2] / "data" / "raw" / "가상데이터"
Q07 = "사내 자료를 넣어도 되는지 기준이 있나요?"


class FakeLLM:
    available = True

    def __init__(self, out=None):
        self.out, self.calls = out, 0

    def call_tool(self, system, user, tool, max_tokens=800):
        self.calls += 1
        assert "@" not in user
        return self.out


class DownLLM:
    available = False

    def call_tool(self, *a, **k):
        return None


def rec(event_id, d, q=None, attended=True, survey=None, event_type="HR 특강", pid="P1"):
    return ParticipantContext(participant_id=pid, event_id=event_id, participation_id=f"part-{event_id}",
                              event_name=f"행사 {event_id}", event_type=event_type, event_date=d, name="홍길동",
                              email="hong@a.example", company="가상회사", attended=attended, pre_event_question=q,
                              survey=survey)


def agent(llm=None):
    ref = load_reference()
    ref.known_questions, ref.known_path = {}, None
    return InterestAgent(ref, load_articles(DATA), date(2026, 10, 1), llm=llm)


def design_case():
    """설계서 §4.4: E01 설문 Q5=INT-04·Q6 검토 중·Q7 예 / E02·E05 같은 INT-07 질문 (E05는 불참)."""
    s = SurveyAnswer(response_id="S-E01", desired_topic="직무별 AI 교육 과정", adoption_intent="considering",
                     contact_requested=True)
    return [rec("E01", date(2026, 7, 9), survey=s, event_type="대표 특강"),
            rec("E02", date(2026, 7, 23), Q07), rec("E05", date(2026, 9, 10), Q07, attended=False)]


def test_design_example_reproduced():
    p = build_profile(design_case(), agent())
    top = p.interests[0]
    assert (top.interest_id, top.role, top.evidence_type) == ("INT-07", "primary", "explicit")
    assert top.question_record_count == 2 and top.distinct_question_events == 2 and top.repeated_records
    assert top.span_days == 49 and top.survey_count == 0
    assert [e.record_id for e in top.evidence] == ["part-E02", "part-E05"]
    sec = next(e for e in p.interests if e.interest_id == "INT-04")
    assert sec.role == "secondary" and sec.survey_count == 1 and sec.evidence[0].record_id == "S-E01"
    assert (p.engagement.registrations, p.engagement.attended) == (3, 2)
    assert p.adoption_intent.status == "검토 중" and p.adoption_intent.source_event_id == "E01"
    assert p.contact_requested.requested is True
    assert p.taxonomy_version == "0.1"


def test_profile_has_no_personal_info():
    dump = build_profile(design_case(), agent()).model_dump_json()
    for secret in ("홍길동", "hong@a.example", "가상회사"):
        assert secret not in dump


def test_same_question_in_one_event_counts_once():
    r = rec("E02", date(2026, 7, 23), Q07)
    p = build_profile([r, r], agent())            # 같은 기록 재처리
    assert p.interests[0].question_record_count == 1 and not p.interests[0].repeated_records


def test_evidence_checked_against_original():
    recs = design_case()
    idx = record_index(recs)
    good = Evidence(record_id="part-E02", kind="question", event_id="E02", quote="사내 자료를 넣어도 되는지",
                    record_date=date(2026, 7, 23))
    fake_quote = good.model_copy(update={"quote": "원문에 없는 문장"})
    wrong_event = good.model_copy(update={"event_id": "E05"})
    ghost = good.model_copy(update={"record_id": "part-nope"})
    ok, issues = check_evidence([good, fake_quote, wrong_event, ghost], idx)
    assert ok == [good] and len(issues) == 3


def test_ambiguous_question_without_llm_is_unresolved_and_flagged():
    p = build_profile([rec("E01", date(2026, 7, 9), "음 이것저것 두루 궁금합니다")], agent(DownLLM()))
    assert not [e for e in p.interests if e.evidence_type == "explicit"]
    assert p.unresolved and p.unresolved[0].record_id == "part-E01"
    assert p.llm_failed and p.requires_review


def test_llm_classifies_new_wording_and_records_purpose():
    out = {"topics": [{"topic": "생성형 AI 보안·규정", "evidence": "회사 문서를 AI에 넣어도 안전한가",
                       "confidence": 0.9}], "needs_human_answer": True, "reason": "x",
           "specific_interest": "회사 문서의 AI 입력 허용 범위", "purpose": "허용 조건 파악"}
    llm = FakeLLM(out)
    p = build_profile([rec("E02", date(2026, 7, 23), "회사 문서를 AI에 넣어도 안전한가 알고 싶어요")], agent(llm))
    top = p.interests[0]
    assert top.interest_id == "INT-07" and top.specific_interest == "회사 문서의 AI 입력 허용 범위"
    assert top.purpose == "허용 조건 파악" and not p.llm_failed


def test_inferred_only_is_not_review():
    p = build_profile([rec("E01", date(2026, 7, 9), event_type="대표 특강")], agent())
    assert p.interests and all(e.evidence_type == "inferred" for e in p.interests)
    assert not any(e.requires_review for e in p.interests)


# ---- FR-037 설문 Q5 자유 서술 · LLM 결과 재사용 · FR-040 참석 빈도 -------------------------------------------
def test_q5_free_text_is_classified_by_llm_without_question_or_title():
    seen = {}

    class Spy(FakeLLM):
        def call_tool(self, system, user, tool, max_tokens=800):
            seen["user"] = user
            return super().call_tool(system, user, tool, max_tokens)

    llm = Spy({"topics": [{"topic": "현업 부서 자동화", "evidence": "", "confidence": 0.8}], "needs_human_answer": False,
               "reason": "x"})
    s = SurveyAnswer(response_id="S1", desired_topic="엑셀 보고서를 알아서 만들어주는 방법", adoption_intent=None)
    p = build_profile([rec("E03", date(2026, 8, 6), q=Q07, survey=s, event_type="빌더톤")], agent(llm))
    survey_entry = next(e for e in p.interests if e.survey_count == 1)
    assert survey_entry.interest_id == "INT-06" and survey_entry.evidence_type == "inferred"
    assert survey_entry.evidence[0].quote == "엑셀 보고서를 알아서 만들어주는 방법" and survey_entry.requires_review
    assert "사전 질문: 없음" in seen["user"] and "직함: 없음" in seen["user"]                      # Q5 분류에는 사전 질문을 보내지 않는다
    assert next(e for e in p.interests if e.question_record_count == 1).interest_id == "INT-07"   # 질문은 그대로 분리


def test_q5_free_text_without_llm_is_flagged():
    s = SurveyAnswer(response_id="S1", desired_topic="그냥 이것저것", adoption_intent=None)
    p = build_profile([rec("E03", date(2026, 8, 6), survey=s)], agent(DownLLM()))
    assert p.llm_failed and p.requires_review and not any(e.survey_count for e in p.interests)


def test_llm_result_reused_from_cache():
    out = {"topics": [{"topic": "생성형 AI 보안·규정", "evidence": "x", "confidence": 0.9}], "needs_human_answer": True,
           "reason": "x"}
    cache, llm = {}, FakeLLM(out)
    q = "회사 문서를 AI에 넣어도 안전한가 알고 싶어요"
    build_profile([rec("E02", date(2026, 7, 23), q)], agent_with_cache(llm, cache))
    first = llm.calls
    p = build_profile([rec("E02", date(2026, 7, 23), q), rec("E05", date(2026, 9, 10), "다른 사람 " + q)],
                      agent_with_cache(llm, cache))
    assert first == 1 and llm.calls == 2 and p.interests         # 같은 입력은 재사용, 새 입력(두 번째 질문)만 호출


def agent_with_cache(llm, cache):
    a = agent(llm)
    a.llm_cache = cache
    return a


def test_input_fingerprint_changes_only_when_inputs_change():
    from ai.agents.profile_builder import input_fingerprint
    ref = load_reference()
    base = design_case()
    assert input_fingerprint(base, ref) == input_fingerprint(list(reversed(base)), ref)
    more = base + [rec("E06", date(2026, 9, 24), "예산이 한정적일 때의 순서가 궁금합니다.")]
    assert input_fingerprint(more, ref) != input_fingerprint(base, ref)


def test_attendance_frequency_breaks_ties_among_inferred():
    """직함·행사로만 추정할 때, 연결된 유형의 행사에 더 많이 참석한 관심사가 앞선다 (FR-040)."""
    recs = [rec("E01", date(2026, 7, 9), event_type="빌더톤"), rec("E03", date(2026, 8, 6), event_type="빌더톤"),
            rec("E05", date(2026, 9, 10), event_type="커뮤니티")]
    p = build_profile(recs, agent())
    inferred = [e for e in p.interests if e.evidence_type == "inferred"]
    assert inferred[0].topic == "현업 부서 자동화" and inferred[0].related_event_attended == 2


# ---- FR-050 관련 글 없으면 추천하지 않음 · FR-043 담당자 수정 반영 ------------------------------------------------
NO_MATCH_Q = "보안 규정이 있는데 임원 승인 절차는 어떻게 하나요"       # 주제는 보안·규정이지만 제목과 유사도 0.06


def test_no_related_article_means_no_recommendation_when_agent_agrees():
    llm = FakeLLM({"topics": [], "needs_human_answer": True, "best_article_id": None, "reason": "승인 절차를 다룬 글 없음"})
    r = agent(llm).run(rec("E01", date(2026, 7, 9), NO_MATCH_Q))
    assert r.primary_topic == "생성형 AI 보안·규정"
    assert r.recommendation.article_id is None and r.recommendation.answer_status == "담당자 답변 필요"
    assert "추천하지 않음" in r.recommendation.reason and llm.calls == 1


def test_without_agent_topic_article_is_kept_as_reference_but_flagged():
    r = agent(DownLLM()).run(rec("E01", date(2026, 7, 9), NO_MATCH_Q))
    assert r.recommendation.article_id and r.recommendation.answer_status == "담당자 답변 필요"
    assert "질문에 직접 답하는 글이 없음" in r.recommendation.reason


def test_agent_picks_article_when_related():
    a = agent(FakeLLM())
    cand = next(x for x in a.articles if x.topic == "생성형 AI 보안·규정")
    a.llm = FakeLLM({"topics": [], "needs_human_answer": True, "best_article_id": cand.article_id, "reason": "관련 있음"})
    r = a.run(rec("E01", date(2026, 7, 9), NO_MATCH_Q))
    assert r.recommendation.article_id and r.recommendation.reason.startswith("에이전트 판단")


def test_manual_edit_becomes_primary_and_keeps_ai_evidence():
    from ai.agents.profile_builder import apply_manual_edit
    a = agent()
    p = build_profile(design_case(), a)
    assert p.interests[0].interest_id == "INT-07"
    p = apply_manual_edit(p, a.ref, "AI 전환 로드맵", "ops.lee", "상담에서 확인")
    top = p.interests[0]
    assert (top.interest_id, top.role, top.manually_set, top.edited_by) == ("INT-02", "primary", True, "ops.lee")
    old = next(e for e in p.interests if e.interest_id == "INT-07")
    assert old.role == "secondary" and old.evidence and not old.manually_set      # AI 분류 근거는 보존
    assert sum(e.role == "primary" for e in p.interests) == 1


def test_same_question_gets_same_judgement_regardless_of_person():
    """추천 글 판단은 질문과 후보 글만으로 정한다 — 직함·설문이 달라도 같은 판단, LLM 은 한 번만 호출."""
    prompts = []

    class Spy(FakeLLM):
        def call_tool(self, system, user, tool, max_tokens=800):
            prompts.append(user)
            return super().call_tool(system, user, tool, max_tokens)

    a = agent(Spy({"topics": [], "needs_human_answer": True, "best_article_id": None, "reason": "관련 글 없음"}))
    a.llm_cache = {}
    s = SurveyAnswer(response_id="S9", desired_topic="AI 도입 우선순위", adoption_intent="yes")
    r1 = a.run(rec("E01", date(2026, 7, 9), NO_MATCH_Q, pid="P1"))
    r2 = a.run(ParticipantContext(**{**rec("E02", date(2026, 7, 23), NO_MATCH_Q, pid="P2").model_dump(),
                                     "job_title": "대표", "survey": s}))
    assert len(prompts) == 1                                                   # 두 번째는 캐시
    assert "직함: 없음" in prompts[0] and "설문 Q5(듣고 싶은 주제): 없음" in prompts[0]
    assert r1.recommendation.article_id == r2.recommendation.article_id is None
    assert r1.recommendation.answer_status == r2.recommendation.answer_status


def test_answer_needed_is_always_flagged_for_staff():
    """추천을 비우거나 확인이 필요해도 결과를 숨기지 않고 needs_review 와 사유로 남긴다."""
    llm = FakeLLM({"topics": [], "needs_human_answer": True, "best_article_id": None, "reason": "승인 절차를 다룬 글 없음"})
    r = agent(llm).run(rec("E01", date(2026, 7, 9), NO_MATCH_Q))
    assert r.recommendation.answer_status == "담당자 답변 필요" and r.recommendation.article_id is None
    assert r.needs_review and any(x.startswith("담당자 답변 필요: 관련 발행 글이 없어") for x in r.review_reasons)
    r2 = agent(DownLLM()).run(rec("E01", date(2026, 7, 9), NO_MATCH_Q))              # LLM 없이도 남는다
    assert r2.needs_review and any(x.startswith("담당자 답변 필요") for x in r2.review_reasons)
    p = build_profile([rec("E01", date(2026, 7, 9), NO_MATCH_Q)], agent(llm))
    assert p.needs_answer_events == ["E01"] and p.requires_review


def test_approved_answer_without_topic_still_resolves_for_new_applicants():
    """담당자가 승인한 질문은 주제가 비어 있어도 새 신청자에게 '답변 있음'이고 담당자 필요 항목으로 다시 올라오지 않는다."""
    from ai.context.reference import normalize_text
    llm = FakeLLM({"topics": [], "needs_human_answer": True, "best_article_id": None, "reason": "x"})
    a = agent(llm)
    a.approved_questions = {normalize_text(NO_MATCH_Q)}
    r = a.run(rec("E01", date(2026, 7, 9), NO_MATCH_Q))
    assert r.recommendation.answer_status == "글로 안내 가능" and not r.needs_review and llm.calls == 0
    assert "승인한 답변" in r.recommendation.reason
