"""사용자·권한 API (FR-167, H-12 ① 사용자 목록). 본부장·매니저만 (권한정책 v0.9 4.1), 영업팀은 403."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.orm import get_db
from app.modules.user_admin import service
from app.security.roles import Actor, require

router = APIRouter(prefix="/api/users", tags=["users"])
manager = require("head", "ops")


class RoleIn(BaseModel):
    role: str
    reason: Optional[str] = None


@router.get("")
def get_users(db: Session = Depends(get_db), _: Actor = Depends(manager)):
    return {"users": service.list_users(db),
            "roles": [{"role": r, "label": service.ROLE_LABEL[r]} for r in service.ROLES]}


@router.get("/role-changes")
def get_role_changes(login_id: Optional[str] = None, db: Session = Depends(get_db), _: Actor = Depends(manager)):
    return {"changes": service.role_changes(db, login_id)}


@router.put("/{login_id}/role")
def put_role(login_id: str, body: RoleIn, db: Session = Depends(get_db), actor: Actor = Depends(manager)):
    """역할 바꾸기. 바뀐 사람의 기존 로그인은 끊기고, 다시 로그인하면 새 역할 화면이 열린다."""
    try:
        return service.change_role(db, login_id, body.role, actor.name, actor.role, body.reason)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except service.RoleChangeError as e:
        raise HTTPException(422, str(e))
