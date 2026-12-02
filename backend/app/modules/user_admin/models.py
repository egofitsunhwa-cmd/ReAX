"""역할 변경 기록 (FR-167, 권한정책 v0.9 9장 '계정과 역할 변경은 작업 기록에 남김', 3장 4번 '고치거나 지울 수 없음').

user_accounts 테이블(김선화, security/models.py)은 그대로 쓰고, 기록만 이 테이블에 따로 남긴다.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.orm import Base, now


class UserRoleChange(Base):
    __tablename__ = "user_role_changes"
    __table_args__ = (Index("ix_user_role_changes_login_id", "login_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    login_id: Mapped[str] = mapped_column(String(64))          # 역할이 바뀐 사람
    old_role: Mapped[str] = mapped_column(String(16))
    new_role: Mapped[str] = mapped_column(String(16))
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    changed_by: Mapped[str] = mapped_column(String(64))        # 바꾼 사람 (로그인 아이디)
    changed_by_role: Mapped[str] = mapped_column(String(16))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
