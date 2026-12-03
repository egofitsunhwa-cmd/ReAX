"""답변 모음 · 메일 초안 · 초안 수정 이력 · 콘텐츠 전달 이력."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Index, Uuid, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.orm import Base, now


class AnswerEntry(Base):
    """FR-195·196·197 답변 모음. 운영 매니저·영업팀장이 작성하고 본부장이 승인한다.
    승인된 답은 같은 질문의 맞춤 초안에 재사용되고, 관심사 에이전트의 확인 캐시로도 쓰인다."""
    __tablename__ = "answer_entries"
    __table_args__ = (Index("ix_answer_entries_question_norm", "question_norm"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    question_norm: Mapped[str] = mapped_column(String(300))
    answer_text: Mapped[str] = mapped_column(Text)
    topic: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    article_id: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    field_answer_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)   # 행사장에서 답한 사람
    event_id: Mapped[Optional[str]] = mapped_column(Text, ForeignKey("events.event_id"), nullable=True)
    author: Mapped[str] = mapped_column(String(64))
    author_role: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="draft")            # draft | approved
    approved_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Draft(Base):
    """메일 초안. 본문은 {{호칭}} 등 토큰 상태로 저장한다 (NFR-006)."""
    __tablename__ = "drafts"
    __table_args__ = (Index("ix_drafts_kind_status", "kind", "status"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))             # thank_you | custom | answer | regular | newsletter
    participant_id: Mapped[Optional[str]] = mapped_column(Uuid(as_uuid=False), ForeignKey("participants.participant_id"), nullable=True)
    recipient_email: Mapped[str] = mapped_column(String(200))
    event_id: Mapped[Optional[str]] = mapped_column(Text, ForeignKey("events.event_id"), nullable=True)
    issue_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)  # 정기 콘텐츠 회차
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    # ready | needs_answer | blocked | excluded  (발송·승인 흐름은 C의 workflows 가 이어받음)
    status: Mapped[str] = mapped_column(String(16))
    reasons: Mapped[list] = mapped_column(JSONB, default=list)
    article_ids: Mapped[list] = mapped_column(JSONB, default=list)
    personalization: Mapped[list] = mapped_column(JSONB, default=list)
    policy: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    edited_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # FR-059 발송 예정 시각(감사 메일은 행사 다음 날 오전). sent_at 은 가상 발송 처리 시각 (NFR-013: 실제 메일은 보내지 않는다)
    scheduled_send_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # FR-070 맞춤 연락·답변 메일은 행사 후 7일을 넘기면 보내지 않는다 (None 이면 기한 없음)
    deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # 승인된 메일만 나간다 (정책 §1). 문안·받는 사람·글이 바뀌면 다시 승인해야 하므로 변경 시 비운다
    approved_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class DraftRevision(Base):
    """FR-096·097·193 초안 수정·재생성 이력."""
    __tablename__ = "draft_revisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    draft_id: Mapped[int] = mapped_column(ForeignKey("drafts.id"))
    version: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(16))                       # generate | edit | regenerate
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    editor: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ContentDelivery(Base):
    """FR-085 참가자별 전달 글 기록. 같은 글을 다시 보내지 않는 데 쓴다 (FR-203)."""
    __tablename__ = "content_deliveries"
    __table_args__ = (Index("ix_content_deliveries_recipient_email", "recipient_email"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipient_email: Mapped[str] = mapped_column(String(200))
    participant_id: Mapped[Optional[str]] = mapped_column(Uuid(as_uuid=False), ForeignKey("participants.participant_id"), nullable=True)
    article_id: Mapped[str] = mapped_column(String(16))
    draft_id: Mapped[int] = mapped_column(ForeignKey("drafts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    issue_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class MaterialsApproval(Base):
    """FR-060 강사의 발표 자료 공유 승인. 승인 기록이 있을 때만 감사 메일에 자료 링크를 넣는다."""
    __tablename__ = "event_materials_approvals"
    event_id: Mapped[str] = mapped_column(Text, ForeignKey("events.event_id"), primary_key=True)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)      # 예: 강사 확인 방법·일시
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ThankYouAutoSend(Base):
    """감사 메일 예약 자동 발송 설정(행사별). 켜져 있으면 서버가 정기적으로 **승인된 초안 중 예정 시각이 지난 것**만 가상 발송한다.
    자동으로 승인하지는 않는다 (메일 정책 §1)."""
    __tablename__ = "thank_you_auto_send"
    event_id: Mapped[str] = mapped_column(Text, ForeignKey("events.event_id"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_result: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)


class EventMailHistory(Base):
    """이 시스템을 쓰기 전의 감사 메일 발송 기록 (원본 행사 목록의 '감사 메일 발송일').
    발송일이 있으면 그 행사의 참석자에게 이미 보낸 것이고, 비어 있으면 보내지 못한 행사다. 시스템의 가상 발송(drafts.sent_at)과 구분해 둔다 (EX-018)."""
    __tablename__ = "event_mail_history"
    event_id: Mapped[str] = mapped_column(Text, ForeignKey("events.event_id"), primary_key=True)
    thank_you_sent_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    source: Mapped[str] = mapped_column(String(200))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
