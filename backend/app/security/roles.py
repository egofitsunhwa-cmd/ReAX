"""역할 권한 (FR-167·168, NFR-007 서버 측 검증).

인증(FR-169)은 C 담당 범위라, 여기서는 요청 헤더로 역할을 받는다.
  X-Role: head(마케팅본부장) | ops(행사 운영 매니저) | sales(영업팀장)
  X-User: 사용자 이름 (이력 기록용)
인증이 붙으면 get_actor 만 토큰 기반으로 바꾸면 된다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, Header, HTTPException

Role = Literal["head", "ops", "sales"]
ROLE_LABEL = {"head": "마케팅본부장", "ops": "행사 운영 매니저", "sales": "영업팀장"}


@dataclass
class Actor:
    role: Role
    name: str


def get_actor(x_role: str = Header(..., alias="X-Role"), x_user: str = Header("unknown", alias="X-User")) -> Actor:
    if x_role not in ROLE_LABEL:
        raise HTTPException(401, "X-Role 헤더가 올바르지 않습니다 (head | ops | sales)")
    return Actor(role=x_role, name=x_user)  # type: ignore[arg-type]


def require(*roles: Role):
    def dep(actor: Actor = Depends(get_actor)) -> Actor:
        if actor.role not in roles:
            raise HTTPException(403, f"{ROLE_LABEL[actor.role]} 권한으로는 사용할 수 없습니다")
        return actor
    return dep
