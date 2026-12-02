"""C(한지원) 영업 상태 이력 · 문의 실적 (FR-141·145~147, 2026-12-02 결정)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.orm import Base, now

INQUIRY_STATUSES = ("견적 요청", "미팅 확정")       # FR-145 문의로 세는 상태. 소개서·일반 질문은 제외 (FR-146)


class SalesStatusChange(Base):
    """FR-141 상태 변경 이력 (누가·언제·이전→새). 보류는 다시 연락할 날, 종료는 이유를 함께 남긴다."""
    __tablename__ = "sales_status_changes"
    __table_args__ = (Index("ix_sales_status_changes_handoff_id", "handoff_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handoff_id: Mapped[int] = mapped_column(ForeignKey("sales_handoffs.id"))
    from_status: Mapped[str] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    follow_up_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    changed_by: Mapped[str] = mapped_column(String(64))
    changed_role: Mapped[str] = mapped_column(String(8))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SalesInquiry(Base):
    """FR-145 문의 실적. 고객(참가자)당 1건 — 견적 요청 뒤 미팅 확정이 돼도 처음 한 번만 센다 (FR-141 ②).
    어느 행사의 성과인지(FR-147)는 집계할 때 문의일 기준으로 계산한다."""
    __tablename__ = "sales_inquiries"
    __table_args__ = (UniqueConstraint("participant_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    participant_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("participants.participant_id"))
    handoff_id: Mapped[int] = mapped_column(ForeignKey("sales_handoffs.id"))
    inquiry_type: Mapped[str] = mapped_column(String(16))
    inquiry_date: Mapped[date] = mapped_column(Date)
    recorded_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
