"""발행 글 · 관심사 결과 · 관심사 수정 이력."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Index, Uuid, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.orm import Base, now


class Article(Base):
    """FR-044·045·056 발행 글 메타데이터. 본문은 없고 제목·주제·대상 독자·발행일·링크·채널만 관리."""
    __tablename__ = "articles"
    article_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    published_at: Mapped[date] = mapped_column(Date)
    channel: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(300))
    topic: Mapped[str] = mapped_column(String(64))
    audience: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(String(500))
    # active | needs_check (발행일이 기준일보다 미래 등 날짜가 이상한 글, FR-194: 확인 전 추천 제외)
    status: Mapped[str] = mapped_column(String(16), default="active")
    status_reason: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class InterestRecord(Base):
    """FR-041 관심사 저장 (+ 근거 FR-042, 추천 FR-049, 도입 의도 FR-129·130 신호)."""
    __tablename__ = "interest_records"
    __table_args__ = (Index("ix_interest_records_event_id", "event_id"), UniqueConstraint("participant_id", "event_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    participant_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("participants.participant_id"))
    event_id: Mapped[str] = mapped_column(Text, ForeignKey("events.event_id"))
    primary_topic: Mapped[str] = mapped_column(String(64))
    tags: Mapped[list] = mapped_column(JSONB, default=list)
    adoption: Mapped[dict] = mapped_column(JSONB, default=dict)
    recommendation: Mapped[dict] = mapped_column(JSONB, default=dict)
    engine: Mapped[str] = mapped_column(String(16))
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    new_topic_suggestion: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    edited_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)   # 담당자 수정 시 재분석이 덮어쓰지 않음
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class InterestEdit(Base):
    """FR-043 관심사 수정 이력."""
    __tablename__ = "interest_edits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_id: Mapped[int] = mapped_column(ForeignKey("interest_records.id"))
    before_topic: Mapped[str] = mapped_column(String(64))
    after_topic: Mapped[str] = mapped_column(String(64))
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    editor: Mapped[str] = mapped_column(String(64))
    edited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class InterestProfileRecord(Base):
    """참가자 단위 누적 관심사 프로필 (설계서 §5.6). 근거 기록 ID·인용·집계 수치는 profile JSON 안에 있다.
    LLM 실패 시 이전 정상 결과를 덮어쓰지 않기 위해 llm_failed 를 함께 저장한다."""
    __tablename__ = "interest_profiles"
    participant_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("participants.participant_id"),
                                                primary_key=True)
    taxonomy_version: Mapped[str] = mapped_column(String(16))
    profile: Mapped[dict] = mapped_column(JSONB, default=dict)
    primary_interest_id: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    requires_review: Mapped[bool] = mapped_column(Boolean, default=False)
    llm_failed: Mapped[bool] = mapped_column(Boolean, default=False)
    input_hash: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)   # 입력 지문: 같으면 재분석 생략
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class LLMAnalysisCache(Base):
    """같은 LLM 입력(모델·프롬프트·질문)의 결과 재사용. 새 신청자가 들어와도 기존 질문은 다시 호출하지 않는다.
    입력은 질문·직함·행사 유형·설문 Q5 뿐이며 이름·이메일·회사명은 들어 있지 않다 (NFR-004)."""
    __tablename__ = "llm_analysis_cache"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    model: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
