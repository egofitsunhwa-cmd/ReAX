"""C 파트 승인 요청 · 승인 대기 목록 테스트 (FR-109·110·120). 테스트 전용 PostgreSQL 필요.

  export TEST_DATABASE_URL=postgresql+psycopg://USER:PW@127.0.0.1:5432/reax_test
  python -m pytest backend/tests/test_approval_queue.py -q
"""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]
os.environ["REAX_DISABLE_LLM"] = "1"
TEST_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL(테스트 전용 PostgreSQL DB)이 필요합니다")

AS_OF = "2026-07-10"
H = {r: {"X-Role": r, "X-User": u} for r, u in (("head", "head.kim"), ("ops", "ops.lee"), ("sales", "sales.park"))}


@pytest.fixture(scope="module")
def client():
    """테스트 DB를 비우고 A seed → B 데모(E01 감사·맞춤 초안)를 만든 뒤 API를 띄운다."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    assert "test" in (make_url(TEST_URL).database or ""), "TEST_DATABASE_URL 의 DB 이름에 'test'가 들어가야 합니다"
    os.environ["DATABASE_URL"] = TEST_URL
    # 기준일을 E01(07.09) 다음 날로 고정한다. 맞춤 연락은 행사 후 7일(07.16)까지만 보낼 수 있어서,
    # 실제 오늘이나 10.01 로 두면 E01 맞춤 연락이 전부 '보낼 수 없음'으로 빠진다.
    old_as_of = os.environ.get("REAX_AS_OF")
    os.environ["REAX_AS_OF"] = AS_OF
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
    eng.dispose()
    if old_as_of is None:
        os.environ.pop("REAX_AS_OF", None)
    else:
        os.environ["REAX_AS_OF"] = old_as_of


def _drafts(client, **params):
    return client.get("/api/drafts", params=params, headers=H["ops"]).json()


def test_request_ready_thank_you_and_queue(client):
    ready = [d["id"] for d in _drafts(client, kind="thank_you", event_id="E01", status="ready")]
    assert ready, "E01 감사 메일 준비 완료 초안이 있어야 한다"
    r = client.post("/api/approvals/requests", json={"draft_ids": ready}, headers=H["ops"])
    assert r.status_code == 200
    assert r.json()["requested"] == len(ready) and r.json()["skipped"] == 0

    q = client.get("/api/approvals", headers=H["head"]).json()
    ids = {it["draft_id"] for it in q["items"]}
    assert set(ready) <= ids
    assert q["summary"]["by_kind"]["감사 메일"] >= len(ready)
    g = next(g for g in q["groups"] if g["event_id"] == "E01" and g["kind"] == "thank_you")
    assert g["count"] == g["batch"] + g["individual"] >= len(ready)
    assert all(it["stage_label"] == "승인 대기" for it in q["items"])
    # 한 통씩 확인할 메일에는 이유가 붙는다 (FR-113·114)
    assert all(it["individual_reasons"] for it in q["items"] if it["individual"])


def test_queue_filter_and_ops_can_view(client):
    q = client.get("/api/approvals", params={"kind": "thank_you", "event_id": "E01"}, headers=H["ops"]).json()
    assert q["items"] and all(it["kind"] == "thank_you" and it["event_id"] == "E01" for it in q["items"])


def test_sales_cannot_request_or_view(client):
    any_id = _drafts(client)[0]["id"]
    assert client.get("/api/approvals", headers=H["sales"]).status_code == 403
    assert client.post("/api/approvals/requests", json={"draft_ids": [any_id]}, headers=H["sales"]).status_code == 403


def test_duplicate_and_not_ready_are_skipped(client):
    pending = client.get("/api/approvals", headers=H["ops"]).json()["items"][0]["draft_id"]
    not_ready = [d for d in _drafts(client) if d["status"] != "ready"]
    ids = [pending] + [d["id"] for d in not_ready[:3]] + [999999]
    res = {x["draft_id"]: x for x in client.post("/api/approvals/requests", json={"draft_ids": ids},
                                                 headers=H["head"]).json()["results"]}
    assert res[pending]["ok"] is False and "이미 승인 대기" in res[pending]["message"]
    for d in not_ready[:3]:
        assert res[d["id"]]["ok"] is False and "요청할 수 없습니다" in res[d["id"]]["message"]
    assert res[999999]["message"] == "초안이 없습니다"


def test_edit_after_request_needs_re_request(client):
    q = client.get("/api/approvals", headers=H["ops"]).json()
    target = q["items"][0]["draft_id"]
    d = client.get(f"/api/drafts/{target}", headers=H["ops"]).json()
    r = client.patch(f"/api/drafts/{target}", json={"body": d["body"] + "\n\n감사합니다."}, headers=H["ops"])
    assert r.status_code == 200

    q2 = client.get("/api/approvals", headers=H["ops"]).json()
    assert target not in {it["draft_id"] for it in q2["items"]}
    assert target in q2["needs_re_request_draft_ids"] and q2["summary"]["needs_re_request"] >= 1

    if r.json()["status"] == "ready":
        again = client.post("/api/approvals/requests", json={"draft_ids": [target]}, headers=H["ops"]).json()
        assert again["requested"] == 1
        hist = client.get(f"/api/approvals/{target}/history", headers=H["head"]).json()
        assert [h["action"] for h in hist] == ["request", "request"]
        assert hist[1]["note"] == "다시 요청" and hist[1]["draft_version"] > hist[0]["draft_version"]


def test_history_unknown_draft(client):
    assert client.get("/api/approvals/999999/history", headers=H["head"]).status_code == 404


# ---------------------------------------------------------------- 승인 (FR-111~119)
def _pending(client, **params):
    return client.get("/api/approvals", params=params, headers=H["head"]).json()["items"]


def test_ops_cannot_approve_without_delegation(client):
    target = _pending(client)[0]["draft_id"]
    r = client.post("/api/approvals/approve", json={"draft_ids": [target]}, headers=H["ops"])
    assert r.status_code == 403
    assert target in {it["draft_id"] for it in _pending(client)}          # 그대로 승인 대기


def test_batch_with_individual_mail_approves_nothing(client):
    items = _pending(client, kind="thank_you", event_id="E01")
    ind = [it for it in items if it["individual"]]
    batch = [it for it in items if not it["individual"]]
    if not ind or not batch:
        pytest.skip("한 통씩 메일과 묶음 메일이 둘 다 있어야 하는 검사")
    r = client.post("/api/approvals/approve", json={"draft_ids": [batch[0]["draft_id"], ind[0]["draft_id"]]},
                    headers=H["head"])
    assert r.status_code == 409
    assert r.json()["detail"]["problems"][0]["draft_id"] == ind[0]["draft_id"]
    assert batch[0]["draft_id"] in {it["draft_id"] for it in _pending(client)}  # 하나도 승인 안 됨


def test_thank_you_group_approval(client):
    items = _pending(client, kind="thank_you", event_id="E01")
    batch = [it["draft_id"] for it in items if not it["individual"]]
    keep = batch[-1]
    body = {"event_id": "E01", "kind": "thank_you", "exclude_draft_ids": [keep], "dry_run": True}
    preview = client.post("/api/approvals/approve-group", json=body, headers=H["head"]).json()
    assert preview["will_approve"] == len(batch) - 1 and keep not in preview["draft_ids"]
    assert any(x["draft_id"] == keep for x in preview["left_out"])
    assert {x["draft_id"] for x in preview["left_out"]} >= {it["draft_id"] for it in items if it["individual"]}
    assert keep in {it["draft_id"] for it in _pending(client)}               # 확인만 하고 승인 안 함

    done = client.post("/api/approvals/approve-group", json={**body, "dry_run": False}, headers=H["head"]).json()
    assert done["approved"] == len(batch) - 1
    left = {it["draft_id"] for it in _pending(client)}
    assert keep in left and not (set(done["draft_ids"]) & left)
    d = client.get(f"/api/drafts/{done['draft_ids'][0]}", headers=H["ops"]).json()
    assert d["approved_by"] == "head.kim" and d["approved_at"]
    hist = client.get(f"/api/approvals/{done['draft_ids'][0]}/history", headers=H["ops"]).json()
    assert hist[-1]["action"] == "approve" and hist[-1]["note"].startswith("묶음 승인 · ")
    assert hist[-1]["to_label"] == "발송 대기"


def test_single_approval_and_head_cancel(client):
    target = _pending(client)[0]["draft_id"]
    r = client.post("/api/approvals/approve", json={"draft_ids": [target]}, headers=H["head"])
    assert r.status_code == 200 and r.json()["approved"] == 1
    assert client.post(f"/api/approvals/{target}/cancel", json={}, headers=H["ops"]).status_code == 403
    c = client.post(f"/api/approvals/{target}/cancel", json={"reason": "문구 다시 보기"}, headers=H["head"])
    assert c.status_code == 200 and c.json()["stage_label"] == "승인 대기"
    assert client.get(f"/api/drafts/{target}", headers=H["ops"]).json()["approved_at"] is None
    assert target in {it["draft_id"] for it in _pending(client)}


def test_delegation_lets_ops_approve_on_behalf(client):
    custom = [d["id"] for d in _drafts(client, kind="custom", event_id="E01", status="ready")]
    if not custom:
        pytest.skip("맞춤 연락 준비 완료 초안이 없음")
    client.post("/api/approvals/requests", json={"draft_ids": custom}, headers=H["ops"])
    single = [it for it in _pending(client) if it["draft_id"] in custom and not it["individual"]]
    if not single:
        pytest.skip("묶음으로 승인할 수 있는 맞춤 연락이 없음")
    target = single[0]["draft_id"]
    kind = single[0]["kind"]

    assert client.post("/api/approvals/delegations", json={"kinds": [kind], "start_date": "2026-07-09",
                                                           "end_date": "2026-07-14"}, headers=H["ops"]).status_code == 403
    bad = client.post("/api/approvals/delegations", json={"kinds": [kind], "start_date": "2026-07-14",
                                                          "end_date": "2026-07-09"}, headers=H["head"])
    assert bad.status_code == 409
    dl = client.post("/api/approvals/delegations", json={"kinds": [kind], "start_date": "2026-07-09",
                                                         "end_date": "2026-07-14"}, headers=H["head"])
    assert dl.status_code == 201 and dl.json()["active"] is True

    r = client.post("/api/approvals/approve", json={"draft_ids": [target]}, headers=H["ops"])
    assert r.status_code == 200 and r.json()["delegated"] is True
    d = client.get(f"/api/drafts/{target}", headers=H["ops"]).json()
    assert d["approved_by"] == "ops.lee (본부장 대신 승인)"

    client.post(f"/api/approvals/delegations/{dl.json()['id']}/cancel", headers=H["head"])
    others = [it["draft_id"] for it in _pending(client) if it["kind"] == kind and not it["individual"]]
    if others:
        assert client.post("/api/approvals/approve", json={"draft_ids": others[:1]}, headers=H["ops"]).status_code == 403


def test_reject_then_fix_and_request_again(client):
    target = _pending(client)[0]["draft_id"]
    assert client.post(f"/api/approvals/{target}/reject", json={"reason": ""}, headers=H["head"]).status_code == 409
    r = client.post(f"/api/approvals/{target}/reject", json={"reason": "인사말을 바꿔 주세요"}, headers=H["head"])
    assert r.status_code == 200 and r.json()["stage_label"] == "반려"
    assert target not in {it["draft_id"] for it in _pending(client)}

    same = client.post("/api/approvals/requests", json={"draft_ids": [target]}, headers=H["ops"]).json()
    assert same["requested"] == 0 and "고친 뒤" in same["results"][0]["message"]

    d = client.get(f"/api/drafts/{target}", headers=H["ops"]).json()
    fixed = client.patch(f"/api/drafts/{target}", json={"body": d["body"] + "\n\n늘 감사드립니다."}, headers=H["ops"]).json()
    if fixed["status"] != "ready":
        pytest.skip("고친 문안이 글쓰기 기준 검사에 걸림")
    again = client.post("/api/approvals/requests", json={"draft_ids": [target]}, headers=H["ops"]).json()
    assert again["requested"] == 1
    actions = [h["action"] for h in client.get(f"/api/approvals/{target}/history", headers=H["head"]).json()]
    assert actions[-2:] == ["reject", "request"] and actions[0] == "request"


def test_screen_helpers_logs_permissions_rejected_tab(client):
    logs = client.get("/api/approvals/logs", params={"limit": 5}, headers=H["ops"]).json()
    assert 0 < len(logs) <= 5 and {"subject", "action", "to_label", "actor"} <= set(logs[0])
    head = client.get("/api/approvals/permissions", headers=H["head"]).json()
    assert all(v["batch"] and v["individual"] for v in head["kinds"].values())
    ops = client.get("/api/approvals/permissions", headers=H["ops"]).json()
    assert not any(v["batch"] for v in ops["kinds"].values())                 # 맡긴 기간이 취소된 뒤
    assert client.get("/api/approvals/permissions", headers=H["sales"]).status_code == 403
    q = client.get("/api/approvals", headers=H["ops"]).json()
    assert isinstance(q["rejected"], list)


def test_customer_with_sales_handoff_is_one_by_one(client):
    """FR-112 ② / 권한정책 5.2: 영업팀에 넘어간 고객의 맞춤 연락은 묶음에서 빠지고 한 통씩."""
    from app.db.orm import get_db
    from app.main import app
    from app.modules.sales.models import SalesHandoff
    waiting = [it for it in _pending(client) if it["kind"] in ("custom", "answer") and not it["sales_hold"]]
    if not waiting:
        pytest.skip("승인 대기 중인 맞춤 연락이 없음")
    d = client.get(f"/api/drafts/{waiting[0]['draft_id']}", headers=H["ops"]).json()
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        db.add(SalesHandoff(participant_id=d["participant_id"], event_id=d["event_id"], lead_types=["직접 요청"],
                            priority="high", status="인계 대기", packet={}, rules_version="test"))
        db.commit()
    finally:
        gen.close()
    # 요청한 뒤에 넘어가도 승인 큐는 지금 기준으로 보류를 보여 준다
    item = next(it for it in _pending(client) if it["draft_id"] == d["id"])
    assert item["individual"] is True and item["sales_hold"] is True
    assert "보류 · 영업팀에 넘어감" in item["individual_reasons"]

    # 매니저는 맡긴 기간(한 통씩 포함)이어도 풀 수 없다. 본부장만 한 통씩 '영업 중이지만 보내기'
    dl = client.post("/api/approvals/delegations", json={"kinds": [item["kind"]], "start_date": "2026-07-09",
                                                         "end_date": "2026-07-14", "include_individual": True},
                     headers=H["head"]).json()
    assert client.post("/api/approvals/approve", json={"draft_ids": [d["id"]]}, headers=H["ops"]).status_code == 403
    client.post(f"/api/approvals/delegations/{dl['id']}/cancel", headers=H["head"])
    ok = client.post("/api/approvals/approve", json={"draft_ids": [d["id"]]}, headers=H["head"])
    assert ok.status_code == 200
    hist = client.get(f"/api/approvals/{d['id']}/history", headers=H["head"]).json()
    assert "영업 중이지만 보내기" in hist[-1]["note"]


def test_handoff_for_other_event_does_not_hold(client):
    """12-02 결정: 보류는 사람 × 그 행사. 다른 행사로 넘어간 사람의 이 행사 맞춤·답변은 평소대로 (묶음 승인 가능)."""
    from sqlalchemy import text
    from app.db.orm import get_db
    from app.main import app
    from app.modules.communications.models import Draft
    from app.modules.sales.models import SalesHandoff
    from app.workflows import sending
    from app.workflows.approval import sales_hold
    waiting = [it for it in _pending(client) if it["kind"] in ("custom", "answer") and not it["sales_hold"]]
    if not waiting:
        pytest.skip("승인 대기 중인 맞춤 연락이 없음")
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        d = db.get(Draft, waiting[0]["draft_id"])
        other = db.scalar(text("SELECT event_id FROM events WHERE event_id <> :e ORDER BY event_id LIMIT 1"), {"e": d.event_id})
        if db.query(SalesHandoff).filter_by(participant_id=d.participant_id, event_id=other).count() == 0:
            db.add(SalesHandoff(participant_id=d.participant_id, event_id=other, lead_types=["직접 요청"],
                                priority="high", status="인계 대기", packet={}, rules_version="test"))
            db.commit()
        assert sales_hold(db, d) is False
        assert sending.Snapshot(db, None).held(d) is False          # 발송 일정 쪽도 같은 기준 (held 는 src 를 쓰지 않음)
        same = db.query(SalesHandoff).filter_by(participant_id=d.participant_id, event_id=d.event_id).count()
        assert same == 0
    finally:
        gen.close()
    item = next(it for it in _pending(client) if it["draft_id"] == d.id)
    assert item["sales_hold"] is False
    assert not any("영업" in r for r in item["individual_reasons"])


def test_old_hold_text_is_recomputed(client):
    """예전 문구('보류(영업 진행 중) …')로 저장된 요청도 지금 기준으로: 옛 문구는 빼고, 보류면 새 문구 하나만."""
    from app.db.orm import get_db
    from app.main import app
    from app.workflows.models import ApprovalRequest
    item = next((it for it in _pending(client) if it["kind"] in ("custom", "answer") and not it["sales_hold"]), None)
    if item is None:
        pytest.skip("승인 대기 중인 맞춤 연락이 없음")
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        req = db.get(ApprovalRequest, item["draft_id"])
        req.individual_reasons = list(req.individual_reasons or []) + ["보류(영업 진행 중) · 영업팀에 넘어감"]
        req.individual = True
        db.commit()
    finally:
        gen.close()
    again = next(it for it in _pending(client) if it["draft_id"] == item["draft_id"])
    assert again["individual_reasons"] == item["individual_reasons"] and again["individual"] == item["individual"]


def test_handoff_after_approval_blocks_send(client):
    """승인한 뒤 영업팀에 넘어가면 보낼 수 없다 (본부장이 다시 '영업 중이지만 보내기'로 승인해야 함)."""
    from app.db.orm import get_db
    from app.main import app
    from app.modules.communications.models import Draft
    from app.modules.sales.models import SalesHandoff
    from app.workflows.approval import can_send
    approved = [d for d in _drafts(client, kind="custom") if d["approved_at"] and d["participant_id"]]
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        target = next((d for d in approved if db.query(SalesHandoff).filter_by(participant_id=d["participant_id"]).count() == 0), None)
        if target is None:
            pytest.skip("영업 인계 기록이 없는 승인된 맞춤 연락이 없음")
        assert can_send(db, db.get(Draft, target["id"]))[0] is True
        db.add(SalesHandoff(participant_id=target["participant_id"], event_id=target["event_id"], lead_types=["연락 희망"],
                            priority="high", status="인계 대기", packet={}, rules_version="test"))
        db.commit()
        ok, why = can_send(db, db.get(Draft, target["id"]))
        assert ok is False and "보류 · 영업팀에 넘어감" in why
    finally:
        gen.close()


def test_recheck_before_approval_and_reasons_shown(client):
    """FR-108 승인 직전 재검증(불참으로 바뀌면 승인 안 됨) · FR-205 맞춰 쓴 이유가 목록에 보임."""
    from sqlalchemy import text
    from app.db.orm import get_db
    from app.main import app
    items = _pending(client, kind="thank_you")
    assert all("personalization" in it for it in items)
    target = next(it for it in items if not it["individual"])
    d = client.get(f"/api/drafts/{target['draft_id']}", headers=H["ops"]).json()
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    sql = "UPDATE event_participations SET attendance_status=:s WHERE participant_id=:p AND event_id=:e"
    try:
        db.execute(text(sql), {"s": "absent", "p": d["participant_id"], "e": d["event_id"]}); db.commit()
        r = client.post("/api/approvals/approve", json={"draft_ids": [target["draft_id"]]}, headers=H["head"])
        assert r.status_code == 409
        assert "발송 조건 재검증: 불참으로 바뀜" in r.json()["detail"]["problems"][0]["reason"]
    finally:
        db.execute(text(sql), {"s": "attended", "p": d["participant_id"], "e": d["event_id"]}); db.commit()
        gen.close()


def test_can_send_rule(client):
    """FR-119: 승인된 메일만, 승인 뒤 바뀌지 않았을 때만 보낼 수 있다."""
    from app.db.orm import get_db
    from app.main import app
    from app.modules.communications.models import Draft
    from app.workflows.approval import can_send
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        pending = _pending(client)[0]["draft_id"]
        assert can_send(db, db.get(Draft, pending))[0] is False
        approved = client.post("/api/approvals/approve", json={"draft_ids": [pending]}, headers=H["head"])
        assert approved.status_code == 200
        db.expire_all()
        assert can_send(db, db.get(Draft, pending)) == (True, "")
    finally:
        gen.close()


def test_summary_counts_approved_and_today(client):
    """숫자 카드: 승인하면 '승인 완료'와 '오늘 승인'이 한 통씩 늘고, 승인 대기는 한 통 준다."""
    before = client.get("/api/approvals", headers=H["head"]).json()["summary"]
    target = _pending(client)[0]["draft_id"]
    assert client.post("/api/approvals/approve", json={"draft_ids": [target]}, headers=H["head"]).status_code == 200
    after = client.get("/api/approvals", headers=H["head"]).json()["summary"]
    assert after["approved"] == before["approved"] + 1
    assert after["approved_today"] == before["approved_today"] + 1
    assert after["total"] == before["total"] - 1


def test_logs_show_names_and_no_requirement_numbers(client):
    from app.workflows.approval import actor_name
    logs = client.get("/api/approvals/logs", params={"limit": 50}, headers=H["head"]).json()
    assert logs and all(l["actor_name"] and "FR-" not in (l["note"] or "") for l in logs)
    assert actor_name({"head.kim": "김본부"}, "head.kim", "head") == "김본부"
    assert actor_name({}, "web.head", "head") == "마케팅본부장"           # 계정에 없는 예전 아이디는 역할 이름으로


def _db():
    """테스트 API 와 같은 DB 세션 (테스트에서 초안을 직접 바꿀 때)."""
    from app.db.orm import get_db
    from app.main import app
    return next(app.dependency_overrides[get_db]())


def test_warning_mail_does_not_break_queue_or_notifications(client):
    from app.modules.communications.models import Draft
    from app.workflows.approval import warning_count
    assert warning_count({"warnings": 1}) == 1 and warning_count({"warnings": ["a", "b"]}) == 2
    assert warning_count(None) == 0 and warning_count({"warnings": "x"}) == 1 and warning_count({"warnings": 3.5}) == 0
    target = _pending(client)[0]["draft_id"]
    db = _db()
    d = db.get(Draft, target)
    d.policy = {**(d.policy or {}), "warnings": 1}                      # PolicyReport 는 경고 수를 숫자로 저장한다
    db.commit()
    q = client.get("/api/approvals", headers=H["head"])
    assert q.status_code == 200
    it = next(x for x in q.json()["items"] if x["draft_id"] == target)
    assert it["policy_warnings"] == 1
    assert client.get("/api/notifications", headers=H["head"]).status_code == 200


def test_already_sent_thank_you_is_unsendable(client):
    """이미 감사 메일을 보낸 행사(과거 발송 기록)의 감사 메일은 승인 대기에서 빠지고 승인·발송도 막힌다."""
    from datetime import date
    from app.modules.communications.models import Draft, EventMailHistory
    from app.workflows import approval
    db = _db()
    d = db.query(Draft).filter(Draft.kind == "thank_you", Draft.event_id == "E01", Draft.sent_at.is_(None)).first()
    assert approval.cannot_send(db, d) is None
    db.add(EventMailHistory(event_id="E01", thank_you_sent_on=date(2026, 7, 9), source="test"))
    db.commit()
    try:
        why = approval.cannot_send(db, d)
        assert why and why.startswith("이미 보냄") and "07.09" in why
        assert approval.can_send(db, d)[0] is False
        q = client.get("/api/approvals", headers=H["head"]).json()
        assert not any(it["kind"] == "thank_you" and it["event_id"] == "E01" for it in q["items"])
        assert all(u["blocked_reason"] for u in q["unsendable"])
        assert q["summary"]["unsendable"] == len(q["unsendable"])
        again = client.post("/api/approvals/requests", json={"draft_ids": [d.id]}, headers=H["ops"]).json()
        assert again["requested"] == 0 and again["results"][0]["message"].startswith("이미 보냄")
    finally:
        db.delete(db.get(EventMailHistory, "E01"))
        db.commit()


def test_expired_custom_is_unsendable_and_can_be_cleaned_up(client, monkeypatch):
    """행사 후 7일이 지난 맞춤·답변 메일: '보낼 수 없음'으로 따로 묶고, 승인은 막고, 한 번에 발송 제외로 정리한다."""
    before = {it["draft_id"] for it in _pending(client) if it["kind"] in ("custom", "answer")}
    if not before:
        pytest.skip("승인 대기 중인 맞춤 연락이 없음")
    monkeypatch.setenv("REAX_AS_OF", "2026-07-20")                    # E01 맞춤 연락 기한(07.16)이 지난 날
    q = client.get("/api/approvals", headers=H["head"]).json()
    unsendable = {u["draft_id"]: u for u in q["unsendable"]}
    assert before <= set(unsendable) and not (before & {it["draft_id"] for it in q["items"]})
    assert all(unsendable[i]["blocked_reason"] == "보낼 수 없음: 행사 후 7일이 지났습니다" for i in before)
    target = sorted(before)[0]
    r = client.post("/api/approvals/approve", json={"draft_ids": [target]}, headers=H["head"])
    assert r.status_code == 409 and "7일" in r.json()["detail"]["problems"][0]["reason"]

    ids = sorted(before)
    assert client.post("/api/approvals/exclude-unsendable", json={"draft_ids": ids}, headers=H["sales"]).status_code == 403
    done = client.post("/api/approvals/exclude-unsendable", json={"draft_ids": ids}, headers=H["ops"]).json()
    assert done["excluded"] == len(ids) and not done["skipped"]
    q = client.get("/api/approvals", headers=H["head"]).json()
    assert not (set(ids) & {u["draft_id"] for u in q["unsendable"]})
    assert not (set(ids) & set(q["needs_re_request_draft_ids"]))      # 제외한 메일은 다시 요청 대상도 아니다
    d = client.get(f"/api/drafts/{target}", headers=H["ops"]).json()
    assert d["status"] == "excluded"
    hist = client.get(f"/api/approvals/{target}/history", headers=H["ops"]).json()
    assert hist[-1]["action"] == "exclude" and "7일" in hist[-1]["note"]

    monkeypatch.setenv("REAX_AS_OF", AS_OF)
    fresh = sorted({it["draft_id"] for it in _pending(client)})[:1]   # 보낼 수 있는 메일은 정리되지 않는다
    if fresh:
        kept = client.post("/api/approvals/exclude-unsendable", json={"draft_ids": fresh}, headers=H["ops"]).json()
        assert kept["excluded"] == 0 and kept["skipped"] == fresh


def test_delegate_is_picked_from_ops_managers(client):
    """맡길 사람은 쓰는 중인 운영 매니저 계정 중에서만 고른다 (서버도 확인)."""
    from app.security.models import UserAccount
    db = _db()
    for login_id, name, role, active in (("ops.pick", "박매니저", "ops", True), ("ops.gone", "퇴사자", "ops", False),
                                          ("sales.pick", "최영업", "sales", True)):
        if db.query(UserAccount).filter_by(login_id=login_id).first() is None:
            db.add(UserAccount(login_id=login_id, display_name=name, role=role, password_hash="x", active=active))
    db.commit()
    people = client.get("/api/approvals/delegates", headers=H["head"])
    assert people.status_code == 200
    ids = {p["login_id"] for p in people.json()}
    assert "ops.pick" in ids and not ({"ops.gone", "sales.pick"} & ids)
    assert client.get("/api/approvals/delegates", headers=H["ops"]).status_code == 403

    body = {"kinds": ["newsletter"], "start_date": AS_OF, "end_date": AS_OF}
    for wrong in ("web.ops", "ops.gone", "sales.pick"):                 # 없는 아이디 · 쉬는 계정 · 다른 역할
        r = client.post("/api/approvals/delegations", json={**body, "delegate": wrong}, headers=H["head"])
        assert r.status_code == 409 and "운영 매니저 목록" in r.json()["detail"]["message"]
    ok = client.post("/api/approvals/delegations", json={**body, "delegate": "ops.pick"}, headers=H["head"])
    assert ok.status_code == 201 and ok.json()["delegate_name"] == "박매니저"
    client.post(f"/api/approvals/delegations/{ok.json()['id']}/cancel", headers=H["head"])
