"""로그인·토큰·역할 검증 (FR-167~169, NFR-007). 헤더 방식(개발용)은 끄고 실제 로그인 흐름으로 검사한다."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_b_api import H, client  # noqa: E402,F401  (같은 테스트 DB·픽스처)

PW = "correct-horse-battery"


@pytest.fixture(scope="module")
def users(client):
    from app.db.orm import session_factory
    from app.security.auth import hash_password
    from app.security.models import UserAccount

    with session_factory()() as db:
        for login_id, name, role in (("head.kim", "김본부", "head"), ("ops.lee", "이운영", "ops"), ("sales.park", "박영업", "sales")):
            db.add(UserAccount(login_id=login_id, display_name=name, role=role, password_hash=hash_password(PW, iterations=1000)))
        db.add(UserAccount(login_id="gone", display_name="퇴사", role="ops", password_hash=hash_password(PW, iterations=1000), active=False))
        db.commit()


@pytest.fixture(autouse=True)
def strict(monkeypatch):
    monkeypatch.delenv("REAX_ALLOW_ROLE_HEADER", raising=False)
    from app.security import router as r
    r._failures.clear()


def _login(client, login_id, pw=PW):
    return client.post("/api/auth/login", json={"login_id": login_id, "password": pw})


def _bearer(client, login_id):
    return {"Authorization": "Bearer " + _login(client, login_id).json()["token"]}


def test_login_returns_token_and_me(client, users):
    r = _login(client, "head.kim")
    assert r.status_code == 200 and r.json()["user"] == {"login_id": "head.kim", "name": "김본부", "role": "head", "role_label": "마케팅본부장"}
    assert "password" not in r.text and r.json()["expires_at"] > time.time()
    me = client.get("/api/auth/me", headers={"Authorization": "Bearer " + r.json()["token"]})
    assert me.json()["role"] == "head"


def test_wrong_password_unknown_user_and_disabled_look_the_same(client, users):
    msgs = {_login(client, "head.kim", "nope").json()["detail"], _login(client, "nobody").json()["detail"], _login(client, "gone").json()["detail"]}
    assert len(msgs) == 1 and all(_login(client, x, "nope").status_code == 401 for x in ("head.kim", "nobody"))


def test_lockout_after_repeated_failures(client, users):
    for _ in range(5):
        assert _login(client, "ops.lee", "bad").status_code == 401
    r = _login(client, "ops.lee")                                           # 올바른 비밀번호여도 잠긴 동안은 거부
    assert r.status_code == 429 and "초" in r.json()["detail"]


def test_header_role_is_rejected_when_login_mode(client, users):
    assert client.get("/api/drafts", headers=H["head"]).status_code == 401           # X-Role 은 더 이상 통하지 않는다
    assert client.get("/api/drafts").status_code == 401


def test_roles_are_enforced_by_token(client, users):
    head, ops, sales = (_bearer(client, x) for x in ("head.kim", "ops.lee", "sales.park"))
    assert client.get("/api/drafts", headers=head).status_code == 200
    assert client.get("/api/drafts", headers=ops).status_code == 200
    assert client.get("/api/drafts", headers=sales).status_code == 403              # 영업팀장은 메일 초안 불가
    assert client.post("/api/drafts/approve-batch", headers=ops, json={"kind": "custom", "event_id": "E01"}).status_code == 403   # 승인은 본부장
    assert client.post("/api/drafts/approve-batch", headers=head, json={"kind": "custom", "event_id": "E01"}).status_code == 200


def test_tampered_expired_and_deactivated_tokens(client, users):
    from app.db.orm import session_factory
    from app.security import auth
    from app.security.models import UserAccount

    tok = _login(client, "sales.park").json()["token"]
    body, sig = tok.split(".")
    forged = auth._b64(b'{"sub":"sales.park","role":"head","exp":9999999999}') + "." + sig
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + forged}).status_code == 401     # 역할을 바꾼 토큰
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {body}.x{sig}"}).status_code == 401
    old, _ = auth.issue_token("sales.park", "sales", now=time.time() - auth.TOKEN_TTL_SECONDS - 5)
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + old}).status_code == 401        # 만료
    with session_factory()() as db:                                                                          # 계정을 끄면 기존 토큰도 즉시 무효
        u = db.query(UserAccount).filter_by(login_id="sales.park").one()
        u.active = False
        db.commit()
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + tok}).status_code == 401
    with session_factory()() as db:
        db.query(UserAccount).filter_by(login_id="sales.park").one().active = True
        db.commit()


def test_login_closed_without_secret(client, users, monkeypatch):
    monkeypatch.delenv("REAX_AUTH_SECRET")
    assert _login(client, "head.kim").status_code == 503


def test_password_hash_is_salted_and_not_plain():
    from app.security.auth import hash_password, verify_password
    pw = "plain-password!"          # 짧은 값은 무작위 해시 문자열에 우연히 들어갈 수 있다
    a, b = hash_password(pw, iterations=1000), hash_password(pw, iterations=1000)
    assert a != b and pw not in a and verify_password(pw, a) and not verify_password(pw + "2", a)
    assert not verify_password(pw, "garbage")


def test_session_token_works_for_merge_manager_and_note_author(client, users):
    ops = _bearer(client, "ops.lee")
    assert client.get("/api/participants/merge-candidates", headers=ops).status_code == 200     # 로그인한 운영 매니저
    assert client.get("/api/participants/merge-candidates", headers=_bearer(client, "head.kim")).status_code == 403   # 병합은 운영 매니저만


def test_dev_bootstrap_only_for_local_database(tmp_path, monkeypatch):
    """내 컴퓨터 DB 일 때만 비밀키·데모 계정을 자동으로 만들고, 그 밖에는 아무것도 만들지 않는다."""
    from app.security import bootstrap as b
    assert b.is_local_database("postgresql+psycopg://u@127.0.0.1:5432/x") and b.is_local_database("postgresql+psycopg://u@localhost/x")
    assert not b.is_local_database("postgresql+psycopg://u:p@db.prod.example:5432/x")
    monkeypatch.setattr(b, "SECRET_FILE", tmp_path / ".secret")
    monkeypatch.delenv("REAX_AUTH_SECRET", raising=False)
    b.ensure_secret()
    import os
    assert len(os.environ["REAX_AUTH_SECRET"]) >= 16 and (tmp_path / ".secret").exists()
    first = os.environ["REAX_AUTH_SECRET"]
    monkeypatch.delenv("REAX_AUTH_SECRET")
    b.ensure_secret()
    assert os.environ["REAX_AUTH_SECRET"] == first                       # 같은 컴퓨터에서는 같은 키를 계속 쓴다 (재시작해도 로그인 유지)
    called = []
    monkeypatch.setattr(b, "ensure_secret", lambda: called.append(1))
    b.bootstrap_dev_login(None, "postgresql+psycopg://u:p@db.prod.example:5432/x")   # 원격 DB → 아무 일도 하지 않음
    monkeypatch.setenv("REAX_DEV_BOOTSTRAP", "0")
    b.bootstrap_dev_login(None, "postgresql+psycopg://u@127.0.0.1/x")                # 끄면 하지 않음
    assert called == []


def test_merge_candidates_without_login_or_with_unknown_token_is_401_not_503(client, users):
    """예전 병합 토큰이 서버에 없을 때 503(서버 오류처럼 보임)이 아니라 401(로그인 필요)로 답한다."""
    assert client.get("/api/participants/merge-candidates").status_code == 401
    assert client.get("/api/participants/merge-candidates", headers={"Authorization": "Bearer some-old-local-token"}).status_code == 401
