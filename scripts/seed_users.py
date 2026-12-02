"""로그인 계정 만들기: 마케팅본부장·행사 운영 매니저·영업팀장 (DR-017).

    DATABASE_URL=... python scripts/seed_users.py                 # 임의 비밀번호를 만들어 한 번만 출력
    DATABASE_URL=... python scripts/seed_users.py --password '...'   # 세 계정에 같은 비밀번호 (로컬 시연용)

이미 있는 계정은 건드리지 않는다. 비밀번호를 바꾸려면 --reset 을 붙인다. 비밀번호는 해시로만 저장한다.
"""
import argparse
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db import b_models  # noqa: E402,F401
from app.db.orm import make_engine  # noqa: E402
from app.security.auth import hash_password  # noqa: E402
from app.security.models import UserAccount  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

USERS = [("head.kim", "김본부", "head"), ("ops.lee", "이운영", "ops"), ("sales.park", "박영업", "sales")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--password")
    ap.add_argument("--reset", action="store_true", help="이미 있는 계정의 비밀번호도 새로 정한다")
    args = ap.parse_args()
    if not os.environ.get("DATABASE_URL"):
        sys.exit("DATABASE_URL 이 필요합니다")
    with Session(make_engine()) as db:
        for login_id, name, role in USERS:
            user = db.scalar(select(UserAccount).where(UserAccount.login_id == login_id))
            if user and not args.reset:
                print(f"{login_id}: 이미 있음 (건너뜀)")
                continue
            pw = args.password or secrets.token_urlsafe(9)
            if user:
                user.password_hash, user.active = hash_password(pw), True
            else:
                db.add(UserAccount(login_id=login_id, display_name=name, role=role, password_hash=hash_password(pw)))
            print(f"{login_id} ({name}, {role}) 비밀번호: {pw}")
        db.commit()


if __name__ == "__main__":
    main()
