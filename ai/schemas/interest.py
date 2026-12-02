"""관심사 추출·글 추천 입출력 규격 (B 담당).

A가 넘겨주는 참가자 맥락(ParticipantContext)을 받아,
관심사(InterestResult)와 추천 글(Recommendation)을 돌려줍니다.
필드 이름은 docs/requirements/event_participant_data_contract.md 의 계약 초안을 따릅니다.
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field

# 관심사 판단 근거의 출처. 우선순위(FR-040): 사전 질문 > 설문 Q5 > 직함 > 행사
Source = Literal["pre_question", "survey_q5", "job_title", "event_type", "known_question"]
SOURCE_PRIORITY: dict[str, int] = {
    "known_question": 0,
    "pre_question": 1,
    "survey_q5": 2,
    "job_title": 3,
    "event_type": 4,
}
SOURCE_LABEL = {
    "known_question": "확인된 질문",
    "pre_question": "사전 질문",
    "survey_q5": "설문 Q5",
    "job_title": "직함 추정",
    "event_type": "행사 유형 추정",
}

UNCLASSIFIED = "분류 불가"
NEEDS_HUMAN_ANSWER = "담당자 답변 필요"


class SurveyAnswer(BaseModel):
    response_id: str
    desired_topic: Optional[str] = None        # Q5 원문
    helpful_content: Optional[str] = None      # Q4 원문
    adoption_intent: Optional[Literal["yes", "considering", "no"]] = None  # Q6
    contact_requested: Optional[bool] = None   # Q7


class ParticipantContext(BaseModel):
    """A → B 입력. 행사 참여 1건 단위."""
    participant_id: str
    event_id: str
    participation_id: Optional[str] = None     # 신청 기록 ID (사전 질문의 근거 기록 ID로 사용)
    event_name: str
    event_type: str
    event_date: date
    name: str
    email: str
    company: str
    job_title: Optional[str] = None
    attended: Optional[bool] = None
    marketing_consent: Optional[bool] = None
    pre_event_question: Optional[str] = None
    survey: Optional[SurveyAnswer] = None


class Article(BaseModel):
    article_id: str
    published_at: date
    channel: str
    title: str
    topic: str
    audience: str
    url: str


class InterestTag(BaseModel):
    topic: str
    source: Source
    evidence: str = Field(description="판단 근거가 된 원문 일부")
    confidence: float = Field(ge=0, le=1)
    inferred: bool = Field(description="True면 화면에 '추정'으로 표시 (FR-189)")


class AdoptionSignal(BaseModel):
    """사전 질문·설문에서 찾은 구체적 도입 의도. 리드 판정은 C(rules)가 한다."""
    level: Literal["strong", "planning", "none"]
    evidence: list[str] = []
    reasons: list[str] = []


class Recommendation(BaseModel):
    article_id: Optional[str] = None
    title: Optional[str] = None
    url: Optional[str] = None
    topic: Optional[str] = None
    reason: str
    score: float = 0.0
    answer_status: Literal["글로 안내 가능", "담당자 답변 필요", "질문 없음"]


class InterestResult(BaseModel):
    participant_id: str
    event_id: str
    primary_topic: str
    tags: list[InterestTag]
    adoption: AdoptionSignal
    recommendation: Recommendation
    engine: Literal["rules", "rules+llm", "cache"]
    needs_review: bool = Field(description="담당자 확인 필요 여부 (분류 불가·LLM 미사용 등)")
    review_reasons: list[str] = []
    new_topic_suggestion: Optional[str] = None
    specific_interest: Optional[str] = Field(default=None, description='세부 관심사(개인의 구체적 질문 요지)')
    purpose: Optional[str] = Field(default=None, description='관심 목적(어떤 정보를 원하는지)')
    survey_tags: list[InterestTag] = Field(default=[], description='설문 Q5에서 얻은 관심사 (주제가 질문과 같아도 합치지 않고 따로 보존)')
    llm_failed: bool = Field(default=False, description='LLM이 필요했지만 사용할 수 없었음 → 저장 시 기존 결과를 덮어쓰지 않음')
