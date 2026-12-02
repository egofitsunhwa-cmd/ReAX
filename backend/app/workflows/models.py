"""C 파트 승인 흐름 테이블 (FR-109~120).

메일 초안(drafts, B 테이블)은 고치지 않고, 승인 단계와 기록을 따로 둔다.
- approval_requests: 메일마다 지금 승인 단계 한 줄
- approval_delegations: 본부장이 승인을 맡긴 기간·메일 종류 (FR-115·116)
- approval_logs: 요청·승인·반려 등 모든 변경을 한 줄씩. 고치거나 지우지 않는다 (권한정책 3장 4번)
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.orm import Base, now

PENDING, REJECTED, APPROVED = "pending", "rejected", "approved"
STAGE_LABEL = {PENDING: "승인 대기", REJECTED: "반려", APPROVED: "발송 대기"}   # FR-123: 승인되면 바로 발송 대기


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (Index("ix_approval_requests_stage", "stage"),)
    draft_id: Mapped[int] = mapped_column(ForeignKey("drafts.id"), primary_key=True)
    stage: Mapped[str] = mapped_column(String(16))                       # pending | rejected | approved
    draft_version: Mapped[int] = mapped_column(Integer)                  # 요청할 때의 초안 버전. 바뀌면 다시 요청
    individual: Mapped[bool] = mapped_column(Boolean, default=False)     # 한 통씩 확인할 메일 (FR-113·114)
    individual_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    requested_by: Mapped[str] = mapped_column(String(64))
    requested_role: Mapped[str] = mapped_column(String(16))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class ApprovalDelegation(Base):
    """FR-115·116 본부장이 승인을 맡긴 기간. 맡긴 동안 운영 매니저가 '본부장 대신 승인'할 수 있다."""
    __tablename__ = "approval_delegations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    delegate: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)    # 비우면 운영 매니저 누구나
    kinds: Mapped[list] = mapped_column(JSONB)                                  # thank_you | custom | answer | regular
    include_individual: Mapped[bool] = mapped_column(Boolean, default=False)    # 한 통씩 확인할 메일도 맡기는가
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    canceled_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    canceled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class ApprovalLog(Base):
    __tablename__ = "approval_logs"
    __table_args__ = (Index("ix_approval_logs_draft_id", "draft_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    draft_id: Mapped[int] = mapped_column(ForeignKey("drafts.id"))
    action: Mapped[str] = mapped_column(String(16))                      # request | approve | reject ...
    from_stage: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    to_stage: Mapped[str] = mapped_column(String(16))
    actor: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(16))
    draft_version: Mapped[int] = mapped_column(Integer)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
