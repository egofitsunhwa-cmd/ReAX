"""관심사 에이전트 단위 테스트.  실행: python -m pytest ai/tests -q

LLM은 FakeLLM으로 대체해 '에이전트가 붙었을 때의 동작'과 '검증기가 환각을 막는지'를 확인한다.
"""
from datetime import date
from pathlib import Path

import pytest

from ai.agents.interest_agent import InterestAgent
from ai.context.loader import load_articles, load_participants
from ai.context.reference import load_reference
from ai.schemas.interest import ParticipantContext, SurveyAnswer, UNCLASSIFIED

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "raw" / "가상데이터"
SEND = date(2026, 10, 1)


class FakeLLM:
    def __init__(self, out):
        self.out, self.calls = out, 0

    available = True

    def call_tool(self, system, user, tool, max_tokens=800):
        self.calls += 1
        assert "@" not in user, "LLM 입력에 이메일이 들어가면 안 됨 (NFR-004)"
        return self.out


@pytest.fixture(scope="module")
def articles():
    return load_articles(DATA)


def ref_nocache():
    r = load_reference()
    r.known_questions, r.known_path = {}, None
    return r


def ctx(q=None, title=None, event_type="대표 특강", survey=None):
    return ParticipantContext(participant_id="P", event_id="E01", event_name="CEO 인사이트 특강", event_type=event_type,
                              event_date=date(2026, 7, 9), name="홍길동", email="hong@a.example", company="가상",
                              job_title=title, pre_event_question=q, survey=survey)


def test_loader_reproduces_counts():
    people = load_participants(DATA)
    assert len(people) == 306                                  # 6개 행사 신청 합계
    assert sum(1 for p in people if p.attended) == 250         # 참석 합계
    assert len({p.participant_id for p in people}) == 283      # 이메일 기준 사람 수


def test_known_question_rules(articles):
    agent = InterestAgent(ref_nocache(), articles, SEND)
    r = agent.run(ctx("사내 자료를 넣어도 되는지 기준이 있나요?", "대표"))
    assert r.primary_topic == "생성형 AI 보안·규정"
    assert r.tags[0].source == "pre_question"
    assert r.recommendation.article_id == "A32"
    assert r.recommendation.answer_status == "글로 안내 가능"


def test_priority_question_over_title(articles):
    """직함(개발팀장)보다 사전 질문(보안 규정)이 우선 (FR-040)."""
    r = InterestAgent(ref_nocache(), articles, SEND).run(ctx("사내 자료를 넣어도 되는지 기준이 있나요?", "개발팀장"))
    assert r.primary_topic == "생성형 AI 보안·규정"


def test_no_question_uses_survey_then_title(articles):
    s = SurveyAnswer(response_id="S1", desired_topic="교육 효과 측정", adoption_intent="yes", contact_requested=True)
    r = InterestAgent(ref_nocache(), articles, SEND).run(ctx(None, "대표", survey=s))
    assert r.primary_topic == "교육 효과 측정" and r.tags[0].source == "survey_q5"
    assert r.recommendation.answer_status == "질문 없음"
    assert r.adoption.level == "strong"


def test_rules_only_unseen_question_goes_to_review(articles):
    r = InterestAgent(ref_nocache(), articles, SEND).run(ctx("챗GPT에 고객 정보를 입력해도 괜찮을까요?", "대표"))
    assert r.needs_review
    assert r.recommendation.answer_status == "담당자 답변 필요"


def test_agent_classifies_unseen_question(articles):
    llm = FakeLLM({"topics": [{"topic": "생성형 AI 보안·규정", "evidence": "고객 정보를 입력해도", "confidence": 0.8}],
                   "needs_human_answer": False, "best_article_id": "A32", "reason": "사내 자료 입력 기준 글"})
    r = InterestAgent(ref_nocache(), articles, SEND, llm=llm).run(ctx("챗GPT에 고객 정보를 입력해도 괜찮을까요?", "대표"))
    assert llm.calls == 1 and r.engine == "rules+llm"
    assert r.primary_topic == "생성형 AI 보안·규정"
    assert r.recommendation.article_id == "A32" and r.recommendation.answer_status == "글로 안내 가능"


def test_agent_not_called_when_rules_confident(articles):
    llm = FakeLLM({})
    InterestAgent(ref_nocache(), articles, SEND, llm=llm).run(ctx("교육 전후 차이를 숫자로 보여 줄 수 있나요?", "대표"))
    assert llm.calls == 0


def test_validator_blocks_hallucinated_topic_and_article(articles):
    llm = FakeLLM({"topics": [{"topic": "메타버스 교육", "evidence": "없는 말", "confidence": 0.9}],
                   "needs_human_answer": False, "best_article_id": "A99", "reason": "x"})
    r = InterestAgent(ref_nocache(), articles, SEND, llm=llm).run(ctx("임원들이 AI를 반대하면 어떻게 설득하나요?", None,
                                                                    event_type="커뮤니티"))
    assert all(t.topic != "메타버스 교육" for t in r.tags)
    assert r.recommendation.article_id != "A99"


def test_send_date_excludes_future_articles(articles):
    r = InterestAgent(ref_nocache(), articles, date(2026, 7, 10)).run(ctx("교육 전후 차이를 숫자로 보여 줄 수 있나요?"))
    assert r.recommendation.article_id is None          # 교육 효과 측정 글은 7/26 이후 발행
    assert r.recommendation.answer_status == "담당자 답변 필요"


def test_unknown_title_flagged(articles):
    r = InterestAgent(ref_nocache(), articles, SEND).run(ctx(None, "최고AI책임자"))
    assert r.needs_review and any("직함" in x for x in r.review_reasons)


def test_cache_reuses_confirmed_answer(articles, tmp_path):
    ref = ref_nocache()
    ref.save_known_question("챗GPT에 고객 정보를 입력해도 괜찮을까요?", "생성형 AI 보안·규정", "A32", "글로 안내 가능", "김선화")
    llm = FakeLLM({})
    r = InterestAgent(ref, articles, SEND, llm=llm).run(ctx("챗GPT에 고객 정보를 입력해도 괜찮을까요?", "대표"))
    assert r.engine == "cache" and llm.calls == 0 and r.recommendation.article_id == "A32"
