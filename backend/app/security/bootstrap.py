"""내 컴퓨터(로컬 DB)로 서버를 띄울 때 로그인을 바로 쓸 수 있게 준비한다 (개발 편의).

- 로그인 비밀키(REAX_AUTH_SECRET)가 없으면 이 컴퓨터용 키를 만들어 `data/staging/.reax_auth_secret`(git 제외)에 두고 쓴다.
- 계정이 하나도 없으면 데모 계정 3개(head.kim · ops.lee · sales.park)를 만든다. 비밀번호는 REAX_DEMO_PASSWORD, 없으면 demo-pass-1234.

**DB 가 이 컴퓨터(localhost·127.0.0.1)에 있을 때만** 동작한다. 운영·공유 서버의 DB 에서는 아무것도 만들지 않고,
REAX_DEV_BOOTSTRAP=0 으로 끌 수도 있다. 이미 계정이 있으면 건드리지 않는다.
"""
from __future__ import annotations

import logging
import os
import secrets

from app.core.config import ROOT
from app.security.auth import MIN_SECRET_LENGTH, hash_password
from app.security.models import UserAccount
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)
DEMO_USERS = [("head.kim", "김본부", "head"), ("ops.lee", "이운영", "ops"), ("sales.park", "박영업", "sales")]
SECRET_FILE = ROOT / "data" / "staging" / ".reax_auth_secret"


def is_local_database(url: str) -> bool:
    try:
        return (make_url(url).host or "localhost") in ("localhost", "127.0.0.1", "::1")
    except Exception:  # noqa: BLE001
        return False


def ensure_secret() -> None:
    if len(os.environ.get("REAX_AUTH_SECRET", "")) >= MIN_SECRET_LENGTH:
        return
    if not (SECRET_FILE.exists() and len(SECRET_FILE.read_text().strip()) >= MIN_SECRET_LENGTH):
        SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
        SECRET_FILE.write_text(secrets.token_urlsafe(32))
        SECRET_FILE.chmod(0o600)
    os.environ["REAX_AUTH_SECRET"] = SECRET_FILE.read_text().strip()


def bootstrap_dev_login(engine, database_url: str) -> None:
    """실패해도 서버는 그대로 뜬다 (예: 마이그레이션 전이라 계정 테이블이 아직 없을 때)."""
    if os.environ.get("REAX_DEV_BOOTSTRAP", "1") == "0" or not is_local_database(database_url):
        return
    try:
        ensure_secret()
        with Session(engine) as db:
            if db.scalar(select(UserAccount.id).limit(1)) is not None:
                return
            pw = os.environ.get("REAX_DEMO_PASSWORD", "demo-pass-1234")
            for login_id, name, role in DEMO_USERS:
                db.add(UserAccount(login_id=login_id, display_name=name, role=role, password_hash=hash_password(pw)))
            db.commit()
            log.warning("로컬 개발용 데모 계정을 만들었습니다: %s (비밀번호는 REAX_DEMO_PASSWORD 또는 기본값)",
                        ", ".join(u[0] for u in DEMO_USERS))
    except Exception as e:  # noqa: BLE001
        log.warning("로컬 로그인 준비를 건너뜁니다 (%s) — alembic upgrade head 를 먼저 실행해 주세요", type(e).__name__)
