"""C 파트 발송 일정 · 가상 발송 · 발송 상태 · 승인 지연 알림 테스트 (FR-121·122·123·125, FR-108·119).

  export TEST_DATABASE_URL=postgresql+psycopg://USER:PW@127.0.0.1:5432/reax_test
  python -m pytest backend/tests/test_sending.py -q

시연 기준일(REAX_AS_OF)을 예정일 앞뒤로 옮겨 가며 확인한다.
"""

import os
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]
os.environ["REAX_DISABLE_LLM"] = "1"
os.environ["REAX_APPROVAL_ALERTS"] = "0"         # 주기 점검은 끄고 직접 부른다
os.environ["REAX_AUTO_SEND"] = "0"
TEST_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL(테스트 전용 PostgreSQL DB)이 필요합니다")

H = {r: {"X-Role": r, "X-User": u} for r, u in (("head", "head.kim"), ("ops", "ops.lee"), ("sales", "sales.park"))}


@pytest.fixture(scope="module")
def client():
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    assert "test" in (make_url(TEST_URL).database or ""), "TEST_DATABASE_URL 의 DB 이름에 'test'가 들어가야 합니다"
    os.environ["DATABASE_URL"] = TEST_URL
    eng = create_engine(TEST_URL)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import seed_demo_data
    seed_demo_data.seed(ROOT / "data" / "raw" / "가상데이터", TEST_URL)
    from alembic import command
    from alembic.config import Config
    command.upgrade(Config(str(ROOT / "backend" / "alembic.ini")), "head")

    from app.db import b_models, c_models  # noqa: F401
    from app.db.orm import get_db
    from app.db.schema import events
    from app.main import app
    from app.modules.communications import service as comm
    from app.modules.content import service as content
    from app.modules.participants.b_view import ParticipantView
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    S = sessionmaker(bind=eng, expire_on_commit=False)
    with S() as db:
        db.execute(events.update().where(events.c.event_id == "E01").values(
            materials_url="https://m.example/e01", survey_url="https://s.example/e01"))
        db.commit()
        src = ParticipantView(db.connection())
        content.seed_articles(db)
        content.run_interests(db, src, "E01")
        comm.generate_thank_you(db, src, "E01", "seed")
        comm.generate_custom(db, src, "E01", "seed")

    def override():
        with S() as db:
            yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    os.environ.pop("REAX_AS_OF", None)
    eng.dispose()


def set_day(d: date):
    os.environ["REAX_AS_OF"] = d.isoformat()


def send_day(client) -> date:
    """E01 감사 메일 예정일 (행사 다음 영업일)."""
    d = client.get("/api/drafts", params={"kind": "thank_you", "event_id": "E01", "status": "ready"}, headers=H["ops"]).json()[0]
    return date.fromisoformat(d["scheduled_send_at"][:10])


def _db():
    from app.db.orm import get_db
    from app.main import app
    gen = app.dependency_overrides[get_db]()
    return gen, next(gen)


def _items(client, **params):
    return client.get("/api/sending/items", params=params, headers=H["ops"]).json()


def test_states_follow_approval_flow(client):
    """FR-123 초안 → 승인 대기 → 발송 대기, 오늘/D-1 칩."""
    day = send_day(client)
    set_day(day - timedelta(days=1))
    first = next(x for x in _items(client, kind="thank_you", event_id="E01") if x["state"] == "초안")
    assert "D-1" in first["chips"]
    client.post("/api/approvals/requests", json={"draft_ids": [first["draft_id"]]}, headers=H["ops"])
    st = {x["draft_id"]: x for x in _items(client, kind="thank_you", event_id="E01")}
    assert st[first["draft_id"]]["state"] == "승인 대기"
    set_day(day)
    assert "오늘" in {x["draft_id"]: x for x in _items(client, kind="thank_you", event_id="E01")}[first["draft_id"]]["chips"]


def test_calendar_week(client):
    """FR-121 모든 종류를 날짜별·행사별로 묶은 일정."""
    day = send_day(client)
    set_day(day)
    cal = client.get("/api/sending/schedule", params={"start": day.isoformat(), "days": 7}, headers=H["head"]).json()
    first = cal["days"][0]
    assert first["date"] == day.isoformat() and first["is_today"] is True
    g = next(g for g in first["groups"] if g["kind"] == "thank_you" and g["event_id"] == "E01")
    assert g["time"] == "09:00" and g["count"] == sum(g["states"].values())
    assert set(cal["totals"]) >= {"초안", "승인 대기", "발송 대기", "가상 발송 완료"}
    assert any(gr["kind"] == "custom" for d in cal["days"] for gr in d["groups"])          # 맞춤 연락도 같은 일정표에
    assert cal["simulation"]["real_sent"] == 0 and {"due_approved", "due_blocked", "sent_total"} <= set(cal["simulation"])
    assert client.get("/api/sending/schedule", headers=H["sales"]).status_code == 403


def test_simulate_only_due_and_approved(client):
    """FR-122·119: 예정 시각 전에는 안 보냄, 승인 안 된 메일은 안 보냄, 승인된 메일만 가상 발송. 매니저도 실행 가능."""
    day = send_day(client)
    ready = [x["draft_id"] for x in _items(client, kind="thank_you", event_id="E01") if x["state"] in ("초안", "승인 대기")]
    client.post("/api/approvals/requests", json={"draft_ids": ready}, headers=H["ops"])
    client.post("/api/approvals/approve-group", json={"event_id": "E01", "kind": "thank_you"}, headers=H["head"])
    approved = [x["draft_id"] for x in _items(client, kind="thank_you", event_id="E01") if x["state"] == "발송 대기"]
    assert approved

    set_day(day - timedelta(days=1))
    r = client.post("/api/sending/simulate", json={}, headers=H["ops"]).json()
    assert r["sent"] == 0 and r["not_due"] >= len(approved)

    set_day(day + timedelta(days=1))
    assert client.post("/api/sending/simulate", json={}, headers=H["sales"]).status_code == 403
    r = client.post("/api/sending/simulate", json={"draft_ids": approved[:3]}, headers=H["ops"]).json()
    assert r["virtual"] is True and r["sent"] == 3
    st = {x["draft_id"]: x for x in _items(client, kind="thank_you", event_id="E01")}
    assert all(st[i]["state"] == "가상 발송 완료" for i in approved[:3])
    assert any(x["state"] == "승인 대기" or x["state"] == "초안" for x in st.values())        # 승인 안 된 메일은 그대로
    hist = client.get(f"/api/approvals/{approved[0]}/history", headers=H["head"]).json()
    assert hist[-1]["action"] == "send" and hist[-1]["to_label"] == "가상 발송 완료"
    again = client.post("/api/sending/simulate", json={"draft_ids": approved[:3]}, headers=H["ops"]).json()
    assert again["sent"] == 0                                                                  # 한 번만 보냄


def test_blocked_before_send_keeps_waiting_with_reason(client):
    """FR-108·123 ③: 보내기 직전 불참으로 바뀌면 안 보내고, 상태는 발송 대기 + '발송 막힘: 이유' 칩."""
    from sqlalchemy import text
    day = send_day(client)
    set_day(day + timedelta(days=1))
    target = next(x for x in _items(client, kind="thank_you", event_id="E01") if x["state"] == "발송 대기")
    d = client.get(f"/api/drafts/{target['draft_id']}", headers=H["ops"]).json()
    gen, db = _db()
    sql = "UPDATE event_participations SET attendance_status=:s WHERE participant_id=:p AND event_id=:e"
    try:
        db.execute(text(sql), {"s": "absent", "p": d["participant_id"], "e": d["event_id"]}); db.commit()
        r = client.post("/api/sending/simulate", json={"draft_ids": [target["draft_id"]]}, headers=H["head"]).json()
        assert r["sent"] == 0 and r["blocked"][0]["reason"] == "불참으로 바뀜"
        it = {x["draft_id"]: x for x in _items(client, kind="thank_you", event_id="E01")}[target["draft_id"]]
        assert it["state"] == "발송 대기" and "발송 막힘: 불참으로 바뀜" in it["chips"]
    finally:
        db.execute(text(sql), {"s": "attended", "p": d["participant_id"], "e": d["event_id"]}); db.commit()
        gen.close()
    r = client.post("/api/sending/simulate", json={"draft_ids": [target["draft_id"]]}, headers=H["head"]).json()
    assert r["sent"] == 1                                                                       # 원래대로 돌리면 보냄


def test_sales_handoff_after_approval_blocks_send(client):
    """영업 진행 중 보류: 승인 뒤 영업팀에 넘어가면 보내지 않고 상태는 '보류'."""
    from app.modules.sales.models import SalesHandoff
    custom = [x for x in _items(client, kind="custom", event_id="E01") if x["state"] in ("초안", "승인 대기")]
    if not custom:
        pytest.skip("맞춤 연락 초안이 없음")
    ids = [x["draft_id"] for x in custom]
    client.post("/api/approvals/requests", json={"draft_ids": ids}, headers=H["ops"])
    q = client.get("/api/approvals", params={"kind": "custom", "event_id": "E01"}, headers=H["head"]).json()["items"]
    one = next((x for x in q if not x["individual"]), None) or q[0]
    assert client.post("/api/approvals/approve", json={"draft_ids": [one["draft_id"]]}, headers=H["head"]).status_code == 200
    d = client.get(f"/api/drafts/{one['draft_id']}", headers=H["ops"]).json()
    gen, db = _db()
    try:
        db.add(SalesHandoff(participant_id=d["participant_id"], event_id=d["event_id"], lead_types=["연락 희망"],
                            priority="high", status="인계 대기", packet={}, rules_version="test"))
        db.commit()
    finally:
        gen.close()
    set_day(date.fromisoformat(d["scheduled_send_at"][:10]) + timedelta(days=1))
    r = client.post("/api/sending/simulate", json={"draft_ids": [one["draft_id"]]}, headers=H["ops"]).json()
    assert r["sent"] == 0 and "보류 · 영업팀에 넘어감" in r["blocked"][0]["reason"]
    it = {x["draft_id"]: x for x in _items(client, kind="custom", event_id="E01")}[one["draft_id"]]
    assert it["state"] == "보류"


def test_approval_delay_alerts_d1_then_overdue_max_two(client):
    """FR-125: 하루 전 1번, 기한 지나 1번(최대 2번), 같은 날은 한 통, 본부장·매니저, 처리 결과 추적."""
    q = client.get("/api/approvals", headers=H["head"]).json()["items"]
    target = next(x for x in q if x["scheduled_send_at"])
    day = date.fromisoformat(target["scheduled_send_at"][:10])

    set_day(day - timedelta(days=3))
    client.post("/api/sending/alerts/run", headers=H["ops"])
    gen, db = _db()
    try:
        from sqlalchemy import select
        from app.workflows.models import ApprovalAlert
        assert not list(db.scalars(select(ApprovalAlert).where(ApprovalAlert.draft_id == target["draft_id"])))
    finally:
        gen.close()

    set_day(day - timedelta(days=1))
    r1 = client.post("/api/sending/alerts/run", headers=H["ops"]).json()
    assert r1["created"] >= 1 and r1["d1"] >= 1
    assert client.post("/api/sending/alerts/run", headers=H["ops"]).json()["created"] == 0       # 같은 날 다시 돌려도 중복 없음

    set_day(day + timedelta(days=1))
    r2 = client.post("/api/sending/alerts/run", headers=H["head"]).json()
    assert r2["overdue"] >= 1
    set_day(day + timedelta(days=2))
    client.post("/api/sending/alerts/run", headers=H["head"])                                      # 사흘째: 이 메일은 더 안 넣음
    alerts = client.get("/api/sending/alerts", headers=H["ops"]).json()
    mine = [i for m in alerts["mails"] for i in m["items"] if i["draft_id"] == target["draft_id"]]
    assert sorted(i["stage_label"] for i in mine) == ["D-1", "기한 지남"]                        # 최대 2번
    assert all(i["outcome"] == "아직 대기" for i in mine)
    assert alerts["mails"][0]["recipients"] == ["본부장", "운영 매니저"]
    assert "가상 발송" in alerts["mails"][0]["subject"]
    assert "기한" in alerts["mails"][0]["body"] and "실제로 보내지 않았습니다" in alerts["mails"][0]["body"]   # 알림 메일 미리보기

    client.post("/api/approvals/approve", json={"draft_ids": [target["draft_id"]]}, headers=H["head"])
    after = client.get("/api/sending/alerts", headers=H["ops"]).json()
    assert {i["outcome"] for m in after["mails"] for i in m["items"] if i["draft_id"] == target["draft_id"]} <= {"승인됨", "아직 대기"}
