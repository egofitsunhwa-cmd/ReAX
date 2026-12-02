"""사용자 목록 · 역할 바꾸기 (FR-167, 권한정책 v0.9 4.1 '사용자 추가·삭제, 역할 바꾸기: 매니저 ○ 본부장 ○').

- 계정 테이블(security/models.UserAccount)의 role 값만 바꾼다. 로그인·토큰 코드는 건드리지 않는다.
  로그인 토큰 검사(security/roles.actor_from_token)가 '토큰의 역할 == 계정의 역할'을 보므로,
  역할을 바꾸면 그 사람의 기존 로그인은 자동으로 끊기고 다시 로그인하면 새 역할 화면이 열린다.
- 안전 장치: 내 역할은 내가 바꾸지 않는다(다른 사람이 바꿈). 사용 중인 본부장이 한 명도 없게 만들 수 없다
  (메일 최종 승인을 할 사람이 사라지므로). 꺼진(퇴사) 계정은 역할을 바꾸지 않는다.
- 모든 변경은 user_role_changes 에 남기고, 고치거나 지우는 기능은 두지 않는다.
- 사용자 추가·삭제(끄기)는 이 브랜치 범위가 아니다 (담당 미정).
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.user_admin.models import UserRoleChange
from app.security.models import UserAccount
from app.security.roles import ROLE_LABEL

ROLES = tuple(ROLE_LABEL)            # head | ops | sales
REASON_MAX = 200


class RoleChangeError(ValueError):
    """바꿀 수 없는 경우 (화면에 그대로 보여 줄 문장)."""


def _user(u: UserAccount) -> dict:
    return {"login_id": u.login_id, "name": u.display_name, "role": u.role, "role_label": ROLE_LABEL.get(u.role, u.role),
            "active": u.active, "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}


def list_users(db: Session) -> list[dict]:
    """사용 중인 계정 먼저, 그다음 역할(본부장·매니저·영업팀) 순, 이름 순."""
    order = {r: i for i, r in enumerate(ROLES)}
    rows = sorted(db.scalars(select(UserAccount)), key=lambda u: (not u.active, order.get(u.role, 9), u.display_name))
    return [_user(u) for u in rows]


def change_role(db: Session, login_id: str, new_role: str, actor_login: str, actor_role: str,
                reason: Optional[str] = None) -> dict:
    if new_role not in ROLES:
        raise RoleChangeError("역할은 마케팅본부장·행사 운영 매니저·영업팀장 중 하나여야 합니다")
    user = db.scalar(select(UserAccount).where(UserAccount.login_id == login_id))
    if user is None:
        raise LookupError("사용자를 찾을 수 없습니다")
    if user.login_id == actor_login:
        raise RoleChangeError("내 역할은 내가 바꿀 수 없습니다. 다른 본부장이나 매니저에게 요청해 주세요")
    if not user.active:
        raise RoleChangeError("꺼진 계정은 역할을 바꿀 수 없습니다")
    if user.role == new_role:
        raise RoleChangeError("지금 역할과 같습니다")
    if user.role == "head":
        heads = db.scalar(select(func.count()).select_from(UserAccount)
                          .where(UserAccount.role == "head", UserAccount.active.is_(True)))
        if heads <= 1:
            raise RoleChangeError("사용 중인 마케팅본부장이 한 명은 있어야 합니다 (메일 최종 승인)")
    reason = (reason or "").strip()[:REASON_MAX] or None
    old = user.role
    user.role = new_role
    db.add(UserRoleChange(login_id=user.login_id, old_role=old, new_role=new_role, reason=reason,
                          changed_by=actor_login, changed_by_role=actor_role))
    db.commit()
    return {**_user(user), "old_role": old}


def role_changes(db: Session, login_id: Optional[str] = None, limit: int = 50) -> list[dict]:
    stmt = select(UserRoleChange).order_by(UserRoleChange.id.desc()).limit(limit)
    if login_id:
        stmt = stmt.where(UserRoleChange.login_id == login_id)
    names = {u.login_id: u.display_name for u in db.scalars(select(UserAccount))}
    return [{"id": c.id, "login_id": c.login_id, "name": names.get(c.login_id, c.login_id),
             "old_role": c.old_role, "new_role": c.new_role, "reason": c.reason,
             "changed_by": c.changed_by, "changed_by_name": names.get(c.changed_by, c.changed_by),
             "changed_at": c.changed_at.isoformat()} for c in db.scalars(stmt)]
