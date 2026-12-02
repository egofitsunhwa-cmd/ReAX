"""영업 인계 · 영업 결과."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Index, Uuid, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.orm import Base, now

HANDOFF_STATUSES = ["인계 대기", "연락 완료", "견적 요청", "미팅 확정", "보류", "종료", "영업팀 요청"]  # FR-141·214
OUTCOMES = ["연락 완료", "회신 없음", "소개서 발송", "견적 요청", "미팅 확정", "다음 분기 재연락", "진행 안 함"]


class SalesHandoff(Base):
    """FR-139 영업 인계 목록 1건 = 참가자 × 행사."""
    __tablename__ = "sales_handoffs"
    __table_args__ = (Index("ix_sales_handoffs_status", "status"), UniqueConstraint("participant_id", "event_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    participant_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("participants.participant_id"))
    event_id: Mapped[str] = mapped_column(Text, ForeignKey("events.event_id"))
    lead_types: Mapped[list] = mapped_column(JSONB, default=list)
    priority: Mapped[str] = mapped_column(String(8))
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="인계 대기")
    packet: Mapped[dict] = mapped_column(JSONB, default=dict)     # FR-212 전달 양식 스냅숏
    rules_version: Mapped[str] = mapped_column(String(40))
    status_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class SalesResult(Base):
    """FR-140 결과 입력 · FR-141 상태 · FR-142 후속 약속 · FR-144 이력."""
    __tablename__ = "sales_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handoff_id: Mapped[int] = mapped_column(ForeignKey("sales_handoffs.id"))
    outcome: Mapped[str] = mapped_column(String(16))
    status_after: Mapped[str] = mapped_column(String(16))
    contacted_at: Mapped[date] = mapped_column(Date)
    method: Mapped[str] = mapped_column(String(16))
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    promise_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    promise_owner: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    promise_due: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    recorded_by: Mapped[str] = mapped_column(String(64))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
