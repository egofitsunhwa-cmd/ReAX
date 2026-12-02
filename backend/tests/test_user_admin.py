"""사용자 목록 · 역할 바꾸기 (FR-167, 권한정책 v0.9 4.1·9장). 실제 로그인 토큰으로 검사한다."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_b_api import client  # noqa: E402,F401  (같은 테스트 DB·픽스처)

PW = "correct-horse-battery"
ACCOUNTS = (("ua.head", "가본부", "head"), ("ua.head2", "나본부", "head"), ("ua.ops", "다운영", "ops"),
            ("ua.sales", "라영업", "sales"), ("ua.gone", "마퇴사", "ops"))


@pytest.fixture(scope="module")
def accounts(client):
    from sqlalchemy import select
    from app.db.orm import session_factory
    from app.security.auth import hash_password
    from app.security.models import UserAccount

    with session_factory()() as db:
        for login_id, name, role in ACCOUNTS:
            if db.scalar(select(UserAccount).where(UserAccount.login_id == login_id)) is None:
                db.add(UserAccount(login_id=login_id, display_name=name, role=role, active=login_id != "ua.gone",
                                   password_hash=hash_password(PW, iterations=1000)))
        db.commit()


@pytest.fixture(autouse=True)
def strict(monkeypatch):
    monkeypatch.delenv("REAX_ALLOW_ROLE_HEADER", raising=False)
    from app.security import router as r
    r._failures.clear()


def _bearer(client, login_id):
    r = client.post("/api/auth/login", json={"login_id": login_id, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def _set_role(login_id, role):
    from sqlalchemy import update
    from app.db.orm import session_factory
    from app.security.models import UserAccount
    with session_factory()() as db:
        db.execute(update(UserAccount).where(UserAccount.login_id == login_id).values(role=role))
        db.commit()


def test_head_and_manager_see_users_sales_cannot(client, accounts):
    for who in ("ua.head", "ua.ops"):
        r = client.get("/api/users", headers=_bearer(client, who))
        assert r.status_code == 200
        users = {u["login_id"]: u for u in r.json()["users"]}
        assert users["ua.ops"]["role_label"] == "행사 운영 매니저" and users["ua.gone"]["active"] is False
        assert "password_hash" not in r.text
        assert [x["role"] for x in r.json()["roles"]] == ["head", "ops", "sales"]
    assert client.get("/api/users", headers=_bearer(client, "ua.sales")).status_code == 403
    assert client.get("/api/users").status_code == 401


def test_change_role_logs_and_ends_old_login(client, accounts):
    sales_old = _bearer(client, "ua.sales")
    r = client.put("/api/users/ua.sales/role", headers=_bearer(client, "ua.ops"),
                   json={"role": "ops", "reason": "  행사팀으로 이동  "})
    assert r.status_code == 200 and r.json()["role"] == "ops" and r.json()["old_role"] == "sales"
    assert client.get("/api/auth/me", headers=sales_old).status_code == 401          # 기존 로그인은 끊김
    assert client.get("/api/auth/me", headers=_bearer(client, "ua.sales")).json()["role"] == "ops"   # 다시 로그인하면 새 역할
    log = client.get("/api/users/role-changes", params={"login_id": "ua.sales"}, headers=_bearer(client, "ua.head")).json()["changes"]
    assert log[0]["old_role"] == "sales" and log[0]["new_role"] == "ops" and log[0]["reason"] == "행사팀으로 이동"
    assert log[0]["changed_by"] == "ua.ops" and log[0]["changed_by_name"] == "다운영"
    _set_role("ua.sales", "sales")


def test_guards(client, accounts):
    head = _bearer(client, "ua.head")

    def put(login_id, role, h=head):
        return client.put(f"/api/users/{login_id}/role", headers=h, json={"role": role})
    assert put("ua.head", "ops").status_code == 422                                  # 내 역할은 내가 못 바꿈
    assert put("ua.gone", "head").status_code == 422                                 # 꺼진 계정
    assert put("ua.ops", "ops").status_code == 422                                   # 같은 역할
    assert put("ua.ops", "admin").status_code == 422                                 # 없는 역할
    assert put("nobody", "ops").status_code == 404
    assert put("ua.ops", "head", _bearer(client, "ua.sales")).status_code == 403     # 영업팀은 못 바꿈


def test_last_active_head_cannot_be_demoted(client, accounts):
    from sqlalchemy import select, update
    from app.db.orm import session_factory
    from app.security.models import UserAccount
    with session_factory()() as db:                                                  # 이 테스트 동안 본부장은 ua.head·ua.head2 둘만
        others = [u.login_id for u in db.scalars(select(UserAccount).where(
            UserAccount.role == "head", UserAccount.active.is_(True), UserAccount.login_id.notin_(["ua.head", "ua.head2"])))]
        db.execute(update(UserAccount).where(UserAccount.login_id.in_(others)).values(active=False))
        db.commit()
    try:
        ops = _bearer(client, "ua.ops")
        assert client.put("/api/users/ua.head2/role", headers=ops, json={"role": "ops"}).status_code == 200
        last = client.put("/api/users/ua.head/role", headers=ops, json={"role": "ops"})
        assert last.status_code == 422 and "본부장" in last.json()["detail"]
    finally:
        _set_role("ua.head2", "head")
        with session_factory()() as db:
            db.execute(update(UserAccount).where(UserAccount.login_id.in_(others)).values(active=True))
            db.commit()
