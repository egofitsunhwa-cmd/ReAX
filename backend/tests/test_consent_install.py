"""내 영역을 김선화 코드 자리에 갈아 끼우는 install() — 덮어쓰지 않고 끼우고, 끄면 원래 동작이 나온다."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_b_api import H, client  # noqa: E402,F401  (같은 테스트 DB·픽스처 사용)

from ai.agents import draft_writer as W  # noqa: E402
from app.modules.communications import batch, service, thank_you  # noqa: E402
from app.modules.consent import install as I  # noqa: E402
from app.modules.consent import reasons as R  # noqa: E402

BASE = "/api/contact-criteria"
ORIGINAL: dict = {}  # 김선화 원래 함수 (끼우기 전 상태). 서버 시작(lifespan)이 먼저 끼워 놨을 수 있어 테스트마다 비운 뒤 잡는다


@pytest.fixture(autouse=True)
def clean_state():
    was = I.installed()
    I.uninstall()
    ORIGINAL.update({
        "batch._recheck": batch._recheck, "batch.approve_batch": batch.approve_batch,
        "thank_you.approve_draft": thank_you.approve_draft, "service._individual_content": service._individual_content,
        "thank_you.monitor": thank_you.monitor, "W.write_custom": W.write_custom,
    })
    yield
    I.uninstall()
    if was:                                                                         # 시작 때 끼워져 있었다면 다시 끼워 둔다
        I.install()


@pytest.fixture
def on(clean_state):
    done = I.install()
    yield done
    I.uninstall()


def _db():
    import os
    from sqlalchemy import create_engine
    return create_engine(os.environ["TEST_DATABASE_URL"])


def _sql(stmt, **params):
    from sqlalchemy import text
    with _db().begin() as c:
        return c.execute(text(stmt), params).fetchall() if stmt.lstrip().upper().startswith("SELECT") else c.execute(text(stmt), params)


def _custom_ready(client):
    return next(d for d in client.get("/api/drafts", params={"kind": "custom", "event_id": "E01"}, headers=H["ops"]).json()
                if d["status"] == "ready" and not d["sent_at"] and not d["approved_at"])


# ---------------------------------------------------------------- 끼우기 · 끄기 · 되돌리기
def test_install_swaps_in_and_uninstall_restores_the_original_functions():
    assert I.installed() == []
    done = I.install()
    assert "app.modules.communications.batch._recheck" in done and len(done) == 12
    assert batch._recheck is not ORIGINAL["batch._recheck"] and W.write_custom is not ORIGINAL["W.write_custom"]
    assert I.install() == []                                                        # 두 번 불러도 겹쳐 끼우지 않는다
    I.uninstall()
    assert batch._recheck is ORIGINAL["batch._recheck"] and batch.approve_batch is ORIGINAL["batch.approve_batch"]
    assert thank_you.approve_draft is ORIGINAL["thank_you.approve_draft"] and thank_you.monitor is ORIGINAL["thank_you.monitor"]
    assert service._individual_content is ORIGINAL["service._individual_content"] and W.write_custom is ORIGINAL["W.write_custom"]


def test_legacy_mode_changes_nothing(monkeypatch):
    monkeypatch.setenv("REAX_CONSENT_POLICY", "legacy")
    assert I.install() == [] and I.installed() == []
    assert batch._recheck is ORIGINAL["batch._recheck"]


def test_missing_target_is_skipped_with_a_warning_not_a_crash(monkeypatch, caplog):
    monkeypatch.delattr(batch, "_recheck")                                          # 김선화가 이름을 바꾼 경우
    with caplog.at_level("WARNING"):
        done = I.install()
    try:
        assert "app.modules.communications.batch._recheck" not in done and len(done) == 11
        assert any("_recheck" in r.message for r in caplog.records)
    finally:
        I.uninstall()


# ---------------------------------------------------------------- FR-106 ① 공통 이름
EV = W.EventInfo("E01", "테스트 세미나", date(2026, 7, 9))


def _person(attended=True, consent=True):
    return W.Recipient("p1", "홍길동", "대리", "회사", "a@b.com", consent, attended)


def _custom(r):
    return W.write_custom(EV, r, question=None, topic=None, recommendation=None, answer_status="x", adoption_level="none",
                          approved_answer=None, sender_name="본부장")


def test_exclusion_reasons_use_the_common_names(on):
    assert _custom(_person(attended=False)).reasons[0].startswith(R.ABSENT)
    assert _custom(_person(consent=False)).reasons[0].startswith(R.DECLINED)
    assert _custom(_person(consent=None)).reasons[0].startswith(R.UNCONFIRMED)
    assert W.write_regular(date(2026, 7, 13), _person(consent=False), []).reasons[0].startswith(R.DECLINED)
    assert W.write_newsletter(date(2026, 8, 3), _person(consent=None), []).reasons[0].startswith(R.UNCONFIRMED)
    assert W.write_regular(date(2026, 7, 13), _person(), []).reasons[0].startswith(R.NO_ARTICLE)
    ans = W.write_answer(EV, _person(consent=False), question="Q", approved_answer=W.ApprovedAnswer("답", None, "이운영"),
                         sender_name="본부장")
    assert ans.reasons[0].startswith(R.ANSWERED_ON_SITE)
    assert _custom(_person()).status != "excluded"                                  # 보낼 사람은 그대로


def test_without_install_the_original_wording_stays():
    assert _custom(_person(attended=False)).reasons == ["참석자가 아님"]               # 김선화 원문 그대로


# ---------------------------------------------------------------- FR-099 · FR-108 · FR-199
def test_approval_rechecks_consent_and_answer_mails_go_one_by_one(client, on, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    d = _custom_ready(client)
    _sql("UPDATE consent_records SET consent_status='opted_out' WHERE participant_id=:p AND event_id='E01'", p=d["participant_id"])
    try:
        r = client.post(f"/api/drafts/{d['id']}/approve", headers=H["head"])
        assert r.status_code == 409 and R.DECLINED in r.text
        b = client.post("/api/drafts/approve-batch", headers=H["head"],
                        json={"kind": "custom", "event_id": "E01", "draft_ids": [d["id"]]}).json()
        assert b.get("approved", 0) == 0 and b["recheck_failed"] == 1
        got = client.get(f"/api/drafts/{d['id']}", headers=H["ops"]).json()
        assert got["approved_at"] is None and got["status"] == "blocked" and any(R.DECLINED in x for x in got["reasons"])
    finally:
        _sql("UPDATE consent_records SET consent_status='opted_in' WHERE participant_id=:p AND event_id='E01'", p=d["participant_id"])
        _sql("UPDATE drafts SET status='ready', reasons='[]'::jsonb WHERE id=:i", i=d["id"])

    ans = next(x for x in client.get("/api/drafts", params={"kind": "answer", "event_id": "E01"}, headers=H["ops"]).json()
               if x["status"] != "excluded" and not x["sent_at"])
    _sql("UPDATE drafts SET status='ready', approved_by=NULL, approved_at=NULL WHERE id=:i", i=ans["id"])
    try:
        b = client.post("/api/drafts/approve-batch", headers=H["head"], json={"kind": "answer", "event_id": "E01"}).json()
        assert b.get("approved", 0) == 0 and ans["id"] in b["individual_draft_ids"]
        assert client.post(f"/api/drafts/{ans['id']}/approve", headers=H["head"]).status_code == 200
    finally:
        _sql("UPDATE drafts SET status=:s, approved_by=NULL, approved_at=NULL WHERE id=:i", s=ans["status"], i=ans["id"])


def test_send_time_recheck_names_the_reason(client, on, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-15")                                  # 예정일 지남, 기한 전
    d = _custom_ready(client)
    assert client.post(f"/api/drafts/{d['id']}/approve", headers=H["head"]).status_code == 200
    _sql("UPDATE consent_records SET consent_status='opted_out' WHERE participant_id=:p AND event_id='E01'", p=d["participant_id"])
    try:
        r = client.post("/api/drafts/virtual-send-batch", headers=H["head"],
                        json={"kind": "custom", "event_id": "E01", "draft_ids": [d["id"]]}).json()
        assert r["recheck_failed"] == 1 and r.get("sent", 0) == 0
        got = client.get(f"/api/drafts/{d['id']}", headers=H["ops"]).json()
        assert got["sent_at"] is None and got["approved_at"] is None
        assert any(x.startswith(R.DECLINED) for x in got["reasons"]) and any("발송 직전 확인" in x for x in got["reasons"])
    finally:
        _sql("UPDATE consent_records SET consent_status='opted_in' WHERE participant_id=:p AND event_id='E01'", p=d["participant_id"])
        _sql("UPDATE drafts SET status='ready', reasons='[]'::jsonb, approved_by=NULL, approved_at=NULL, sent_at=NULL WHERE id=:i", i=d["id"])


# ---------------------------------------------------------------- FR-101·105 스위치 · FR-106 ④ 누락
def test_answer_switch_applies_only_while_installed(client, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    live = lambda: [d for d in client.get("/api/drafts", params={"kind": "answer", "event_id": "E01"}, headers=H["ops"]).json()
                    if d["status"] != "excluded" and not d["sent_at"]]
    gen = lambda: client.post("/api/drafts/generate", headers=H["head"], json={"kind": "custom", "event_id": "E01"})
    assert client.put(f"{BASE}/decliner_answer", headers=H["head"], json={"value": False, "reason": "스위치 확인"}).status_code == 200
    try:
        I.install()
        try:
            assert gen().status_code == 200 and live() == []                         # 꺼짐: 답변 초안이 없다
        finally:
            I.uninstall()
        assert gen().status_code == 200 and live()                                   # 끼우지 않으면 김선화 원래 동작
    finally:
        client.post(f"{BASE}/decliner_answer/reset", headers=H["head"], json={"reason": "원복"})
        gen()


def test_excluded_people_are_not_counted_as_missing(client, on, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    ev = lambda: client.get("/api/thank-you/monitor", params={"event_id": "E01"}, headers=H["ops"]).json()[0]
    base = ev()
    ty = next(d for d in client.get("/api/drafts", params={"kind": "thank_you", "event_id": "E01"}, headers=H["ops"]).json()
              if d["status"] != "excluded" and not d["sent_at"])
    _sql("UPDATE drafts SET status='excluded', reasons='[\"이미 보냄\"]'::jsonb WHERE id=:i", i=ty["id"])
    try:
        now = ev()
        assert now["missing"] == base["missing"] and now["excluded"] == base["excluded"] + 1
    finally:
        _sql("UPDATE drafts SET status=:s, reasons='[]'::jsonb WHERE id=:i", s=ty["status"], i=ty["id"])
    I.uninstall()                                                                   # 끼우지 않으면 김선화 원래 계산: 제외된 사람이 누락으로 센다
    _sql("UPDATE drafts SET status='excluded', reasons='[\"이미 보냄\"]'::jsonb WHERE id=:i", i=ty["id"])
    try:
        assert ev()["missing"] == base["missing"] + 1 and "excluded" not in ev()
    finally:
        _sql("UPDATE drafts SET status=:s, reasons='[]'::jsonb WHERE id=:i", s=ty["status"], i=ty["id"])


def test_handed_off_customers_are_held_on_the_drafts_screen(client, on, monkeypatch):
    """메일정책 §3.2·§7: 영업팀에 넘어간 고객의 맞춤 메일은 메일 초안 화면에서도 승인·발송하지 않는다."""
    monkeypatch.setenv("REAX_AS_OF", "2026-07-15")
    d = _custom_ready(client)
    _sql("DELETE FROM sales_handoffs WHERE participant_id=:p AND event_id='E01'", p=d["participant_id"])
    _sql("UPDATE drafts SET approved_by='head.kim', approved_at=now() WHERE id=:i", i=d["id"])     # 넘어가기 전에 승인됨
    _sql("INSERT INTO sales_handoffs (participant_id, event_id, lead_types, priority, status, packet, rules_version, "
         "created_at, updated_at) VALUES (:p, 'E01', '[]'::jsonb, 'normal', '인계 대기', '{}'::jsonb, 'test', now(), now())",
         p=d["participant_id"])
    try:
        r = client.post("/api/drafts/virtual-send-batch", headers=H["head"],
                        json={"kind": "custom", "event_id": "E01", "draft_ids": [d["id"]]}).json()
        assert r.get("sent", 0) == 0 and r["held"] == 1
        _sql("UPDATE drafts SET approved_by=NULL, approved_at=NULL WHERE id=:i", i=d["id"])
        b = client.post("/api/drafts/approve-batch", headers=H["head"],
                        json={"kind": "custom", "event_id": "E01", "draft_ids": [d["id"]]}).json()
        assert b.get("approved", 0) == 0 and b["held"] == 1
        one = client.post(f"/api/drafts/{d['id']}/approve", headers=H["head"])
        assert one.status_code == 409 and "영업팀에 넘어감" in one.text
    finally:
        _sql("DELETE FROM sales_handoffs WHERE participant_id=:p AND event_id='E01'", p=d["participant_id"])
        _sql("UPDATE drafts SET approved_by=NULL, approved_at=NULL, sent_at=NULL WHERE id=:i", i=d["id"])
