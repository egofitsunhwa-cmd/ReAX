"""요구사항 빈 곳 채우기: 고객별 재검사(FR-106 ③) · 최신 동의 값(FR-107) · 임원 직함(FR-113) · 답변 담당 지정(FR-199)."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_b_api import H, client  # noqa: E402,F401  (같은 테스트 DB·픽스처 사용)

from app.modules.communications import service  # noqa: E402
from app.modules.consent import install as I  # noqa: E402

BASE = "/api/consent"


@pytest.fixture
def fresh():
    """서버 시작이 끼워 놨을 수 있으니 비운 상태로 시작하고, 끝나면 원래대로."""
    was = I.installed()
    I.uninstall()
    yield
    I.uninstall()
    if was:
        I.install()


def _db():
    import os
    from sqlalchemy import create_engine
    return create_engine(os.environ["TEST_DATABASE_URL"])


def _sql(stmt, **params):
    from sqlalchemy import text
    with _db().begin() as c:
        res = c.execute(text(stmt), params)
        return res.fetchall() if stmt.lstrip().upper().startswith("SELECT") else None


def _drafts(client, **params):
    return client.get("/api/drafts", params=params, headers=H["ops"]).json()


# ---------------------------------------------------------------- FR-106 ③ 고객 한 명만 다시 검사
def test_recheck_one_participant(client, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    out = {p["participant_id"] for p in client.get("/api/consent/exclusions", params={"kind": "custom", "event_id": "E01"},
                                                   headers=H["ops"]).json()["people"]}
    target = next(d for d in _drafts(client, kind="custom", event_id="E01")
                  if d["status"] == "ready" and not d["sent_at"] and d["participant_id"] not in out)
    _sql("DELETE FROM draft_revisions WHERE draft_id=:i", i=target["id"])
    _sql("DELETE FROM content_deliveries WHERE draft_id=:i", i=target["id"])
    _sql("DELETE FROM drafts WHERE id=:i", i=target["id"])
    assert client.post(f"{BASE}/recheck", params={"participant_id": target["participant_id"]}, headers=H["sales"]).status_code == 403
    r = client.post(f"{BASE}/recheck", params={"participant_id": target["participant_id"]}, headers=H["ops"])
    assert r.status_code == 200 and "E01" in r.json()["events"]
    mine = [d for d in r.json()["new_drafts"] if d["event_id"] == "E01"]                # 다른 행사에도 있는 사람이면 그 행사 초안이 같이 생길 수 있다
    assert [(d["participant_id"], d["kind"]) for d in mine] == [(target["participant_id"], "custom")]
    again = client.post(f"{BASE}/recheck", params={"participant_id": target["participant_id"]}, headers=H["head"]).json()
    assert again["new_drafts"] == []                                                   # 다시 돌려도 더 생기지 않음
    assert client.post(f"{BASE}/recheck", params={"participant_id": "00000000-0000-0000-0000-000000000000"},
                       headers=H["ops"]).status_code == 404


# ---------------------------------------------------------------- FR-107 같은 사람의 동의가 다르면 최신 날짜 우선
def test_latest_consent_wins_across_events(client, fresh):
    from sqlalchemy.orm import Session
    from app.modules.participants.b_view import ParticipantView
    rows = _sql("""SELECT c.participant_id::text, c.event_id, c.consent_status, e.event_date
                   FROM consent_records c JOIN events e USING (event_id)
                   WHERE c.participant_id IN (SELECT participant_id FROM consent_records GROUP BY participant_id HAVING count(*) > 1)
                   ORDER BY c.participant_id, e.event_date""")
    pid = rows[0][0]
    mine = [r for r in rows if r[0] == pid]
    first, last = mine[0], mine[-1]
    assert first[1] != last[1] and first[3] < last[3]
    old = {r[1]: r[2] for r in mine}
    _sql("UPDATE consent_records SET consent_status='opted_in' WHERE participant_id=:p AND event_id=:e", p=pid, e=first[1])
    _sql("UPDATE consent_records SET consent_status='opted_out' WHERE participant_id=:p AND event_id=:e", p=pid, e=last[1])

    def consents():
        with Session(_db()) as db:
            v = ParticipantView(db.connection())
            return {r.event_id: r.marketing_consent for r in v.rows if r.participant_id == pid}
    try:
        before = consents()
        assert before[first[1]] is True and before[last[1]] is False                  # 끼우지 않으면 행사마다 따로(김선화 원래 동작)
        I.install()
        after = consents()
        assert set(after.values()) == {False}                                         # 최신(거부)이 모든 행사에 적용
        _sql("UPDATE consent_records SET consent_status='opted_in' WHERE participant_id=:p AND event_id=:e", p=pid, e=last[1])
        assert set(consents().values()) == {True}                                     # 나중에 다시 동의하면 그 값을 따른다
    finally:
        for e, st in old.items():
            _sql("UPDATE consent_records SET consent_status=:s WHERE participant_id=:p AND event_id=:e", s=st, p=pid, e=e)


# ---------------------------------------------------------------- FR-113 대표·임원 직함은 연락 기준의 값
def test_exec_titles_come_from_contact_criteria(client, fresh):
    ctx = SimpleNamespace(job_title="이사", survey=None)
    assert service.individual_reasons(ctx, None) == []                                # 김선화 고정 목록에 없는 직함
    I.install()
    assert service.individual_reasons(ctx, None) == []                                # 연락 기준에도 아직 없다
    put = client.put("/api/contact-criteria/exec_titles", headers=H["head"],
                     json={"value": ["대표", "이사"], "reason": "이사도 결정권자"})
    assert put.status_code == 200
    try:
        r = service.individual_reasons(ctx, None)                                     # 바꾸자마자 반영 (기억해 둔 값을 비움)
        assert r and "대표·임원" in r[0]
        assert service.individual_reasons(SimpleNamespace(job_title="CTO", survey=None), None) == []   # 빠진 직함은 더는 아니다
        warned = service.individual_reasons(SimpleNamespace(job_title="이사", survey=SimpleNamespace(contact_requested=True)), None)
        assert "대표·임원" in warned[0] and "설문에서 연락을 요청함" in warned[0]       # 김선화 쪽 다른 사유는 그대로 함께
    finally:
        client.post("/api/contact-criteria/exec_titles/reset", headers=H["head"], json={"reason": "원복"})
    assert service.individual_reasons(SimpleNamespace(job_title="CTO", survey=None), None)             # 처음 값으로 돌아오면 다시 임원


# ---------------------------------------------------------------- FR-199 답변 담당 지정
def _needed(client, role, **params):
    return client.get(f"{BASE}/answer-needed", params=params, headers=H[role]).json()


def test_answer_assignment_flow(client):
    base = _needed(client, "ops", event_id="E01")
    assert base and all(r["assignee_role"] == "ops" and r["assigned"] is False and r["state"] == "open" for r in base)
    assert _needed(client, "sales") == []                                              # 지정 전에는 영업팀장에게 없다
    did = base[0]["draft_id"]
    body = {"draft_id": did, "assignee_role": "sales", "assignee_name": "박영업", "note": "제품 가격 질문"}
    assert client.put(f"{BASE}/answer-assignments", json=body, headers=H["ops"]).status_code == 403     # 지정은 본부장
    ok = client.put(f"{BASE}/answer-assignments", json=body, headers=H["head"])
    assert ok.status_code == 200 and ok.json()["assignee_role"] == "sales" and ok.json()["assigned_by"] == "head.kim"
    mine = _needed(client, "sales")
    assert [r["draft_id"] for r in mine] == [did] and mine[0]["question"]
    assert not ({"participant_id", "name", "company"} & set(mine[0]))                  # 영업팀장에게는 누구인지 가린다
    assert did not in [r["draft_id"] for r in _needed(client, "ops", event_id="E01", mine=True)]      # 매니저의 '내 것'에서는 빠진다
    assert any(r["draft_id"] == did and r["assignee_name"] == "박영업" for r in _needed(client, "head", event_id="E01"))
    client.put(f"{BASE}/answer-assignments", json={**body, "assignee_role": "ops", "assignee_name": None}, headers=H["head"])
    assert _needed(client, "sales") == []                                              # 다시 지정하면 바뀐다
    assert client.delete(f"{BASE}/answer-assignments/{did}", headers=H["ops"]).status_code == 403
    assert client.delete(f"{BASE}/answer-assignments/{did}", headers=H["head"]).status_code == 204
    assert client.delete(f"{BASE}/answer-assignments/{did}", headers=H["head"]).status_code == 404
    assert next(r for r in _needed(client, "ops", event_id="E01") if r["draft_id"] == did)["assigned"] is False


def test_answer_assignment_rejects_bad_targets(client):
    ty = next(d for d in _drafts(client, kind="thank_you", event_id="E01"))
    put = lambda **b: client.put(f"{BASE}/answer-assignments", json=b, headers=H["head"])
    assert put(draft_id=ty["id"], assignee_role="ops").status_code == 409              # 답변 메일이 아님
    did = _needed(client, "ops", event_id="E01")[0]["draft_id"]
    assert put(draft_id=did, assignee_role="head").status_code == 422                  # 담당은 매니저·영업팀장만
    assert put(draft_id=999999, assignee_role="ops").status_code == 404
    assert put(draft_id=did, assignee_role="ops", assignee_name="x" * 65).status_code == 422
