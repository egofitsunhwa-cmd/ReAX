"""참가자 단위 누적 관심사 프로필 출력 규격 (설계서 §5.6).

행사 한 건이 아니라 한 사람의 전체 이력(사전 질문·설문·참석)을 묶어 돌려준다.
횟수·날짜 간격·반복 여부는 LLM이 아니라 코드가 근거 기록에서 계산한다.
이름·이메일·회사명은 포함하지 않는다 (NFR-004·006).
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    record_id: str = Field(description="질문=신청 기록(participation_id), 설문=response_id")
    kind: Literal["question", "survey"]
    event_id: str
    quote: str = Field(description="원문 그대로의 구절 (검증기가 원문 포함 여부 확인)")
    record_date: date = Field(description="질문 제출일이 없어 행사일을 대리 날짜로 사용")
    date_basis: Literal["event_date", "response_date"] = "event_date"


class InterestEntry(BaseModel):
    interest_id: str
    topic: str
    role: Literal["primary", "secondary"]
    specific_interest: Optional[str] = None
    purpose: Optional[str] = None
    evidence_type: Literal["explicit", "inferred", "unconfirmed"] = Field(
        description="직접 표현 / 맥락상 추정(직함·행사 유형·낮은 신뢰도) / 미확인")
    evidence: list[Evidence] = []
    question_record_count: int = 0
    distinct_question_events: int = 0
    survey_count: int = 0
    repeated_records: bool = Field(False, description="서로 다른 행사 2곳 이상에서 질문이 확인됨 (독립 질문 여부는 알 수 없음)")
    first_record_date: Optional[date] = None
    last_record_date: Optional[date] = None
    span_days: Optional[int] = None
    specificity: Literal["specific", "general", "unknown"] = "unknown"
    related_event_attended: int = Field(0, description="이 관심사와 연결된 유형의 행사에 실제 참석한 횟수")
    manually_set: bool = Field(False, description='담당자가 직접 지정·수정한 관심사 (FR-043)')
    edited_by: Optional[str] = None
    edit_note: Optional[str] = None
    inferred_basis: list[str] = Field([], description="직함·행사 유형으로 추정한 경우 그 근거 (직접 근거가 없을 때만)")
    requires_review: bool = False
    review_reasons: list[str] = []


class Engagement(BaseModel):
    registrations: int
    attended: int
    attendance_unknown: int = 0


class AdoptionIntent(BaseModel):
    """설문 Q6. 특정 관심사로 자동 귀속하지 않고 응답 시점만 연결한다."""
    status: Optional[Literal["예", "검토 중", "아니오"]] = None
    source_event_id: Optional[str] = None
    record_id: Optional[str] = None
    record_date: Optional[date] = None


class ContactRequest(BaseModel):
    requested: Optional[bool] = None
    source_event_id: Optional[str] = None
    record_id: Optional[str] = None


class UnresolvedQuestion(BaseModel):
    record_id: str
    event_id: str
    quote: str
    reason: str


class InterestProfile(BaseModel):
    participant_id: str
    taxonomy_version: str
    interests: list[InterestEntry]
    unresolved: list[UnresolvedQuestion] = []
    new_topic_candidates: list[str] = []
    engagement: Engagement
    adoption_intent: AdoptionIntent = AdoptionIntent()
    contact_requested: ContactRequest = ContactRequest()
    needs_answer_events: list[str] = Field([], description="담당자 답변이 필요한 질문이 있는 행사")
    engines: list[str] = []
    llm_failed: bool = False
    requires_review: bool = False
    review_reasons: list[str] = []
