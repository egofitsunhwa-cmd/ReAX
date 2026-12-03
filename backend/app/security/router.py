"""로그인 API (FR-169). 로그인 → 토큰 발급, 내 정보 조회."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from app.db.orm import get_db
from app.security import auth
from app.security.models import UserAccount
from app.security.roles import ROLE_LABEL, Actor, get_actor
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/auth", tags=["auth"])

MAX_FAILURES, LOCK_SECONDS = 5, 60
_failures: dict[str, list[float]] = {}          # 로그인 아이디별 최근 실패 시각 (서버를 다시 켜면 초기화)


def _locked(login_id: str) -> int:
    """잠겨 있으면 남은 초, 아니면 0."""
    recent = [t for t in _failures.get(login_id, []) if time.time() - t < LOCK_SECONDS]
    _failures[login_id] = recent
    return int(LOCK_SECONDS - (time.time() - recent[0])) + 1 if len(recent) >= MAX_FAILURES else 0


class LoginIn(BaseModel):
    login_id: str
    password: str


def _me(u: UserAccount) -> dict:
    return {"login_id": u.login_id, "name": u.display_name, "role": u.role, "role_label": ROLE_LABEL[u.role]}


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    """아이디·비밀번호 확인 후 토큰 발급. 아이디가 없든 비밀번호가 틀리든 같은 문구로 답한다. 5회 연속 실패하면 1분간 잠근다."""
    login_id = body.login_id.strip()
    wait = _locked(login_id)
    if wait:
        raise HTTPException(429, f"로그인 시도가 너무 많습니다. {wait}초 뒤에 다시 시도해 주십시오.")
    user = db.scalar(select(UserAccount).where(UserAccount.login_id == login_id))
    ok = auth.verify_password(body.password, user.password_hash if user else auth.DUMMY_HASH)
    if not (user and ok and user.active):
        _failures.setdefault(login_id, []).append(time.time())
        raise HTTPException(401, "아이디 또는 비밀번호가 올바르지 않습니다.")
    _failures.pop(login_id, None)
    token, exp = auth.issue_token(user.login_id, user.role)
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return {"token": token, "expires_at": exp, "user": _me(user)}


@router.get("/me")
def me(actor: Actor = Depends(get_actor), db: Session = Depends(get_db)):
    user = db.scalar(select(UserAccount).where(UserAccount.login_id == actor.name))
    if user is None:                        # 헤더 방식(개발용)으로 들어온 경우
        return {"login_id": actor.name, "name": actor.name, "role": actor.role, "role_label": ROLE_LABEL[actor.role]}
    return _me(user)
