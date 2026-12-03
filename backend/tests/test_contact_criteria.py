"""연락 기준 설정 API (FR-105) · 수신 동의 규칙 표 (FR-099) · 답변 메일 승인 막기 (FR-199)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_b_api import H, client  # noqa: E402,F401  (같은 테스트 DB·픽스처 사용)

BASE = "/api/contact-criteria"


def _items(client, role="head"):
    r = client.get(BASE, headers=H[role])
    assert r.status_code == 200
    return {i["key"]: i for g in r.json()["groups"] for i in g["items"]}, r.json()


def test_sales_cannot_see_and_everyone_sees_the_same_page(client):
    assert client.get(BASE, headers=H["sales"]).status_code == 403                  # 영업팀은 안 보임
    items, page = _items(client, "ops")
    assert page["can_edit"] is False and page["can_request"] is True
    assert _items(client, "head")[1]["can_edit"] is True
    assert items["exec_titles"]["value"] == ["대표", "대표이사", "CEO", "부사장", "전무", "상무", "CTO"]
    assert items["handoff_due_days"]["value"] == 2 and items["handoff_due_days"]["fr"] == "FR-137"
    assert items["handoff_due_days"]["applied"] is True and items["exec_titles"]["applied"] is True      # 영업 인계 규칙이 읽는 값
    assert [g["group"] for g in page["groups"]] == ["수신 동의 규칙", "대표·임원 직함", "영업 인계"]   # 내 항목만
    assert all(i["owner"] == "한지원" for i in items.values())
    for other in ("thank_you_send_time", "approval_alert_time", "holidays", "reply_business_days"):     # 다른 사람 값은 없음
        assert other not in items
    assert items["decliner_answer"]["source"] is None and items["decliner_answer"]["value"] is True


def test_only_head_changes_with_reason_and_history_and_reset(client):
    url = f"{BASE}/handoff_due_days"
    assert client.put(url, headers=H["ops"], json={"value": 4, "reason": "x"}).status_code == 403   # 매니저는 못 바꿈
    assert client.put(url, headers=H["head"], json={"value": 4}).status_code == 422                 # 이유 필수
    assert client.put(url, headers=H["head"], json={"value": 4, "reason": "  "}).status_code == 422
    assert client.put(url, headers=H["head"], json={"value": 99, "reason": "범위"}).status_code == 422
    assert client.put(url, headers=H["head"], json={"value": "4", "reason": "형식"}).status_code == 422
    ok = client.put(url, headers=H["head"], json={"value": 4, "reason": "영업팀 요청"})
    assert ok.status_code == 200 and ok.json()["old"] == 2 and ok.json()["new"] == 4
    items, _ = _items(client)
    assert items["handoff_due_days"]["value"] == 4 and items["handoff_due_days"]["changed"] is True
    h = client.get(f"{BASE}/history", params={"key": "handoff_due_days"}, headers=H["ops"]).json()
    assert h[0]["old_value"] == 2 and h[0]["new_value"] == 4 and h[0]["actor"] == "head.kim" and h[0]["reason"] == "영업팀 요청"
    assert client.post(f"{url}/reset", headers=H["head"], json={}).status_code == 422                # 되돌릴 때도 이유
    r = client.post(f"{url}/reset", headers=H["head"], json={"reason": "처음 값으로"})
    assert r.status_code == 200 and r.json()["new"] == 2
    assert _items(client)[0]["handoff_due_days"]["changed"] is False
    assert client.post(f"{url}/reset", headers=H["head"], json={"reason": "또"}).status_code == 422   # 이미 처음 값
    assert [x["action"] for x in client.get(f"{BASE}/history", params={"key": "handoff_due_days"}, headers=H["head"]).json()] \
        == ["reset", "change"]


def test_value_checks(client):
    def put(key, value):
        return client.put(f"{BASE}/{key}", headers=H["head"], json={"value": value, "reason": "검사"}).status_code
    assert put("exec_titles", []) == 422
    assert put("exec_titles", ["대표", " "]) == 422
    assert put("exclude_absentees", False) == 422                                   # 정책으로 고정된 값
    assert put("nope", 1) == 422
    assert put("thank_you_send_time", "10:00") == 422                               # 다른 사람 값은 여기서 못 바꿈
    assert put("decliner_answer_max_articles", 2) == 422                            # 답변 메일 관련 글은 최대 1편
    assert put("handoff_due_days", 0) == 422 and put("handoff_due_days", 6) == 422     # 영업일 1~5
    assert put("exec_titles", ["대표", "대표", " CEO "]) == 200
    assert _items(client)[0]["exec_titles"]["value"] == ["대표", "CEO"]               # 중복·공백 정리
    assert put("decliner_answer", False) == 200
    client.post(f"{BASE}/exec_titles/reset", headers=H["head"], json={"reason": "정리"})
    client.post(f"{BASE}/decliner_answer/reset", headers=H["head"], json={"reason": "정리"})


def test_manager_change_request_flow(client):
    url = f"{BASE}/exec_titles/change-requests"
    assert client.post(url, headers=H["head"], json={"value": ["대표"], "reason": "x"}).status_code == 403   # 요청은 매니저
    assert client.post(url, headers=H["ops"], json={"value": ["대표", "이사"]}).status_code == 422          # 이유 필수
    assert client.post(url, headers=H["ops"], json={"value": ["대표", "대표이사", "CEO", "부사장", "전무", "상무", "CTO"],
                                                  "reason": "같음"}).status_code == 422                   # 지금 값과 같음
    r = client.post(url, headers=H["ops"], json={"value": ["대표", "대표이사", "이사"], "reason": "이사도 결정권자"})
    assert r.status_code == 201
    rid = r.json()["id"]
    assert _items(client, "head")[1]["pending_requests"] >= 1                       # 본부장에게 알림(대기 건수)
    assert client.post(f"{BASE}/change-requests/{rid}/apply", headers=H["ops"], json={}).status_code == 403
    done = client.post(f"{BASE}/change-requests/{rid}/apply", headers=H["head"], json={"note": "확인"})
    assert done.status_code == 200 and done.json()["status"] == "applied"
    assert _items(client)[0]["exec_titles"]["value"] == ["대표", "대표이사", "이사"]
    last = client.get(f"{BASE}/history", params={"key": "exec_titles"}, headers=H["head"]).json()[0]
    assert last["action"] == "request_applied" and last["requested_by"] == "ops.lee"
    assert client.post(f"{BASE}/change-requests/{rid}/apply", headers=H["head"], json={}).status_code == 422   # 두 번 처리 불가
    r2 = client.post(url, headers=H["ops"], json={"value": ["대표"], "reason": "줄이자"}).json()["id"]
    # 본부장이 판단할 정보: 지금 값 → 새 값, 요청한 사람, 시각, 이유
    pend = client.get(f"{BASE}/change-requests", params={"status": "pending"}, headers=H["head"]).json()["requests"]
    p = next(x for x in pend if x["id"] == r2)
    assert p["current_value"] == ["대표", "대표이사", "이사"] and p["proposed_value"] == ["대표"]
    assert p["requested_by"] == "ops.lee" and p["requested_by_name"] and p["created_at"] and p["reason"] == "줄이자"
    # 반려는 이유가 꼭 있어야 한다
    assert client.post(f"{BASE}/change-requests/{r2}/reject", headers=H["head"], json={}).status_code == 422
    assert client.post(f"{BASE}/change-requests/{r2}/reject", headers=H["head"], json={"note": "  "}).status_code == 422
    rej = client.post(f"{BASE}/change-requests/{r2}/reject", headers=H["head"], json={"note": "유지"})
    assert rej.json()["status"] == "rejected" and _items(client)[0]["exec_titles"]["value"] == ["대표", "대표이사", "이사"]
    # 반려한 건도 변경 이력에 남는다 (값은 그대로)
    last = client.get(f"{BASE}/history", params={"key": "exec_titles"}, headers=H["head"]).json()[0]
    assert last["action"] == "request_rejected" and last["reason"] == "유지" and last["requested_by"] == "ops.lee"
    assert last["new_value"] == ["대표"] and last["old_value"] == ["대표", "대표이사", "이사"]
    # 매니저는 '내 변경 요청'에서 결과와 반려 이유를 보고, 상단 알림으로도 안다
    mine = client.get(f"{BASE}/change-requests", params={"mine": "true"}, headers=H["ops"]).json()["requests"]
    m = next(x for x in mine if x["id"] == r2)
    assert m["status"] == "rejected" and m["decision_note"] == "유지" and m["decided_by_name"]
    assert all(x["requested_by"] == "ops.lee" for x in mine)
    alerts = {i["key"]: i for i in client.get("/api/notifications", headers=H["ops"]).json()["items"]}
    assert alerts["criteria_request_results"]["count"] >= 2 and alerts["criteria_request_results"]["href"].startswith("/contact-criteria")
    assert "criteria_request_results" not in {i["key"] for i in client.get("/api/notifications", headers=H["head"]).json()["items"]}
    client.post(f"{BASE}/exec_titles/reset", headers=H["head"], json={"reason": "정리"})


def test_rules_table_endpoint(client):
    rows = {r["kind"]: r for r in client.get(f"{BASE}/rules", headers=H["ops"]).json()["rules"]}
    assert set(rows) == {"thank_you", "custom", "answer", "regular", "newsletter", "reply"}
    assert "수신 미동의" in rows["custom"]["reasons"] and "현장에서 이미 답함" in rows["answer"]["reasons"]
    assert client.get(f"{BASE}/rules", headers=H["sales"]).status_code == 403


def test_answer_mail_without_answer_or_with_promo_cannot_be_approved(client):
    """FR-199 ②③ 답이 없으면 '답변 필요'로 두고 승인 막기, 홍보 문구가 있으면 승인 막기 (기존 초안 상태 흐름 확인)."""
    answers = [d for d in client.get("/api/drafts", params={"kind": "answer", "event_id": "E01"}, headers=H["ops"]).json()
               if d["status"] != "excluded"]
    assert answers
    for d in answers:
        if d["status"] in ("needs_answer", "blocked"):
            r = client.post(f"/api/drafts/{d['id']}/approve", headers=H["head"])
            assert r.status_code == 409                                              # 막힘
        assert "이음 진단" not in d["body"] and "다음 행사" not in d["body"]            # 서비스 소개·다음 행사 안내 없음


# --- FR-106 ③④ 정보가 바뀐 뒤 자동 재검사 · 누락 알림에서 제외자 빼기 -----------------------
def _db():
    import os
    from sqlalchemy import create_engine
    return create_engine(os.environ["TEST_DATABASE_URL"])


def _drop_draft(draft_id: int):
    from sqlalchemy import text
    with _db().begin() as c:
        for t in ("draft_revisions", "content_deliveries"):
            c.execute(text(f"DELETE FROM {t} WHERE draft_id = :i"), {"i": draft_id})
        c.execute(text("DELETE FROM drafts WHERE id = :i"), {"i": draft_id})


def _pick_custom(client):
    # 영업팀에 넘어간 사람 등 제외 사유가 있는 사람은 다시 만들어지지 않으므로 고르지 않는다
    out = {p["participant_id"] for p in client.get("/api/consent/exclusions", params={"kind": "custom", "event_id": "E01"},
                                                   headers=H["ops"]).json()["people"]}
    return next(d for d in client.get("/api/drafts", params={"kind": "custom", "event_id": "E01"}, headers=H["ops"]).json()
                if d["status"] == "ready" and not d["sent_at"] and d["participant_id"] not in out)


def test_recheck_adds_only_the_freed_person_and_leaves_others(client, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")                                   # 행사 다음 날: 기한(7/16) 전
    target = _pick_custom(client)
    out = {p["participant_id"] for p in client.get("/api/consent/exclusions", params={"kind": "custom", "event_id": "E01"},
                                                   headers=H["ops"]).json()["people"]}
    drafts = lambda: client.get("/api/drafts", params={"event_id": "E01"}, headers=H["ops"]).json()
    before = {d["id"]: (d["version"], d["status"]) for d in drafts() if d["participant_id"] not in out}   # 제외 사유가 있는 사람은 보류로 바뀔 수 있다
    _drop_draft(target["id"])                                                        # '사유가 풀리기 전'에는 이 사람 초안이 없던 상태
    assert client.post("/api/consent/recheck", params={"event_id": "E01"}, headers=H["sales"]).status_code == 403
    r = client.post("/api/consent/recheck", params={"event_id": "E01"}, headers=H["ops"]).json()
    assert [(d["participant_id"], d["kind"]) for d in r["new_drafts"]] == [(target["participant_id"], "custom")]   # 그 사람만 새로
    assert r["new_drafts"][0]["status"] == "ready"
    after = {d["id"]: (d["version"], d["status"]) for d in drafts()}
    assert all(after[i] == v for i, v in before.items() if i != target["id"])         # 다른 사람 초안은 버전·상태 그대로
    again = client.post("/api/consent/recheck", params={"event_id": "E01"}, headers=H["head"]).json()
    assert again["new_drafts"] == []                                                 # 다시 돌려도 더 생기지 않음
    assert client.post("/api/consent/recheck", params={"event_id": "NOPE"}, headers=H["ops"]).status_code == 404


def test_recheck_marks_past_deadline_instead_of_creating(client, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    target = _pick_custom(client)
    _drop_draft(target["id"])
    monkeypatch.setenv("REAX_AS_OF", "2026-07-20")                                   # 기한(7/16 18:00) 지남
    r = client.post("/api/consent/recheck", params={"event_id": "E01"}, headers=H["head"]).json()
    mine = [d for d in r["new_drafts"] if d["participant_id"] == target["participant_id"]]
    assert mine and mine[0]["status"] == "excluded" and any(x.startswith("기한 지남") for x in mine[0]["reasons"])


# --- 갈아 끼우는 연결 지점 (hooks.py): 남의 코드를 고치지 않고 같은 모양의 함수만 둔다 ---------------
def test_nothing_overrides_other_peoples_code(client):
    from datetime import date
    from app.modules.communications import schedule
    assert not hasattr(schedule, "set_overrides")                                   # 발송 일정은 김선화 코드 값 그대로
    t = schedule.scheduled_send_at(date(2026, 7, 9))
    assert (t.hour, t.minute) == (9, 0)
    items, _ = _items(client)
    applied = {k for k, i in items.items() if i["applied"]}
    assert applied == {"exec_titles", "handoff_due_days", "decliner_answer"}         # 영업 인계 규칙·답변 메일 스위치가 실제로 읽는 값


def test_hook_recheck_matches_rules_and_has_same_shape(client, monkeypatch):
    """FR-099·108 recheck_ok 는 batch._recheck 와 같은 모양 — 동의가 거부로 바뀌면 막히고 사유 이름이 나온다."""
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from app.modules.communications import batch
    from app.modules.communications.models import Draft
    from app.modules.consent import hooks
    from app.modules.participants.b_view import ParticipantView
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    d = _pick_custom(client)
    with Session(_db()) as db:
        src, draft = ParticipantView(db.connection()), db.get(Draft, d["id"])
        assert hooks.recheck_ok(db, src, draft) is True and batch._recheck(db, src, draft) is True
    with _db().begin() as c:                                                         # 최신 동의가 우선이라(FR-107) 그 사람의 모든 행사 동의를 거부로
        rows = c.execute(text("SELECT event_id, consent_status FROM consent_records WHERE participant_id=:p"),
                         {"p": d["participant_id"]}).fetchall()
        c.execute(text("UPDATE consent_records SET consent_status='opted_out' WHERE participant_id=:p"), {"p": d["participant_id"]})
    try:
        with Session(_db()) as db:
            src, draft = ParticipantView(db.connection()), db.get(Draft, d["id"])
            assert hooks.recheck_ok(db, src, draft) is False and batch._recheck(db, src, draft) is False   # 판단이 같다
            assert hooks.recheck_reason(db, src, draft).startswith("수신 미동의")
    finally:
        with _db().begin() as c:
            for ev, st in rows:
                c.execute(text("UPDATE consent_records SET consent_status=:s WHERE participant_id=:p AND event_id=:e"),
                          {"s": st, "p": d["participant_id"], "e": ev})


def test_hook_answer_switch_excluded_and_reason_text(client):
    from sqlalchemy.orm import Session
    from app.modules.consent import hooks
    with Session(_db()) as db:
        assert hooks.answer_enabled(db) is True
    client.put(f"{BASE}/decliner_answer", headers=H["head"], json={"value": False, "reason": "확인"})
    with Session(_db()) as db:
        assert hooks.answer_enabled(db) is False
        assert isinstance(hooks.excluded_participants(db, "E01"), set)
    client.post(f"{BASE}/decliner_answer/reset", headers=H["head"], json={"reason": "원복"})
    assert hooks.reason_text("thank_you", False, True, "a@b.co") == "불참"
    assert hooks.reason_text("custom", True, False, "a@b.co").startswith("수신 미동의")
    assert hooks.reason_text("custom", True, True, "a@b.co") is None
