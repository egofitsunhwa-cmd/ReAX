"""연락 기준 저장 (FR-105): 현재 값 · 변경 이력 · 매니저의 변경 요청."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.orm import Base, now


class ContactCriterion(Base):
    """바뀐 항목만 저장한다. 행이 없으면 코드의 처음 값(DEFAULTS)을 쓴다 → '처음 값으로 되돌리기' = 행 삭제."""
    __tablename__ = "contact_criteria"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[object] = mapped_column(JSONB)
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ContactCriteriaHistory(Base):
    """누가·언제·무엇을·왜 바꿨는지. 이유는 필수 (FR-105 ④)."""
    __tablename__ = "contact_criteria_history"
    __table_args__ = (Index("ix_contact_criteria_history_key", "key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64))
    old_value: Mapped[object] = mapped_column(JSONB, nullable=True)
    new_value: Mapped[object] = mapped_column(JSONB, nullable=True)
    action: Mapped[str] = mapped_column(String(16))                    # change | reset | request_applied
    reason: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(16))
    requested_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)   # 변경 요청으로 바뀐 경우 요청자
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ContactCriteriaRequest(Base):
    """매니저의 변경 요청. 본부장이 적용하거나 반려한다 (본부장 화면에 대기 건수로 알림)."""
    __tablename__ = "contact_criteria_requests"
    __table_args__ = (Index("ix_contact_criteria_requests_status", "status"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64))
    proposed_value: Mapped[object] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(Text)
    requested_by: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="pending")   # pending | applied | rejected
    decided_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    decision_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
