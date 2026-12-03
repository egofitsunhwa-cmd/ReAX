"""역할 권한 (FR-167·168, NFR-007 서버 측 검증) — 로그인 토큰 기반 (FR-169).

요청은 `Authorization: Bearer <로그인 토큰>` 으로 인증한다. 서버가 서명·만료와 계정 상태(사용 중인지, 역할이 그대로인지)를 확인한다.
개발·테스트에서만 헤더 방식(X-Role·X-User)을 쓸 수 있으며, 환경변수 REAX_ALLOW_ROLE_HEADER=1 일 때만 열린다 (기본은 닫힘).
  X-Role: head(마케팅본부장) | ops(행사 운영 매니저) | sales(영업팀장)
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal, Optional

from app.db.orm import get_db
from app.security import auth
from app.security.models import UserAccount
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

Role = Literal["head", "ops", "sales"]
ROLE_LABEL = {"head": "마케팅본부장", "ops": "행사 운영 매니저", "sales": "영업팀장"}


@dataclass
class Actor:
    role: Role
    name: str            # 이력에 남기는 사용자 식별자 (로그인 아이디)


def header_mode_enabled() -> bool:
    return os.environ.get("REAX_ALLOW_ROLE_HEADER", "").strip().lower() in ("1", "true", "yes")


def actor_from_token(token: str, db: Session) -> Actor:
    data = auth.decode_token(token)
    if data is None:
        raise HTTPException(401, "로그인이 만료되었거나 올바르지 않습니다. 다시 로그인해 주십시오.", headers={"WWW-Authenticate": "Bearer"})
    user = db.scalar(select(UserAccount).where(UserAccount.login_id == data["sub"]))
    if user is None or not user.active or user.role != data["role"]:
        raise HTTPException(401, "사용할 수 없는 계정입니다. 다시 로그인해 주십시오.", headers={"WWW-Authenticate": "Bearer"})
    return Actor(role=user.role, name=user.login_id)  # type: ignore[arg-type]


def get_actor(authorization: Optional[str] = Header(None), x_role: Optional[str] = Header(None, alias="X-Role"),
              x_user: str = Header("unknown", alias="X-User"), db: Session = Depends(get_db)) -> Actor:
    if authorization and authorization.lower().startswith("bearer "):
        return actor_from_token(authorization[7:].strip(), db)
    if x_role and header_mode_enabled():
        if x_role not in ROLE_LABEL:
            raise HTTPException(401, "X-Role 헤더가 올바르지 않습니다 (head | ops | sales)")
        return Actor(role=x_role, name=x_user)  # type: ignore[arg-type]
    raise HTTPException(401, "로그인이 필요합니다.", headers={"WWW-Authenticate": "Bearer"})


def require(*roles: Role):
    def dep(actor: Actor = Depends(get_actor)) -> Actor:
        if actor.role not in roles:
            raise HTTPException(403, f"{ROLE_LABEL[actor.role]} 권한으로는 사용할 수 없습니다")
        return actor
    return dep
