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
    assert items["handoff_due_days"]["value"] == 7 and items["handoff_due_days"]["fr"] == "FR-137"
    assert items["thank_you_send_time"]["source"] == "김선화 요구사항 (FR-059)"           # 출처 표시
    assert items["approval_alert_time"]["value"] == "08:30" and "FR-125" in items["approval_alert_time"]["source"]
    assert items["decliner_answer"]["source"] is None and items["decliner_answer"]["value"] is True


def test_only_head_changes_with_reason_and_history_and_reset(client):
    url = f"{BASE}/handoff_due_days"
    assert client.put(url, headers=H["ops"], json={"value": 5, "reason": "x"}).status_code == 403   # 매니저는 못 바꿈
    assert client.put(url, headers=H["head"], json={"value": 5}).status_code == 422                 # 이유 필수
    assert client.put(url, headers=H["head"], json={"value": 5, "reason": "  "}).status_code == 422
    assert client.put(url, headers=H["head"], json={"value": 99, "reason": "범위"}).status_code == 422
    assert client.put(url, headers=H["head"], json={"value": "5", "reason": "형식"}).status_code == 422
    ok = client.put(url, headers=H["head"], json={"value": 5, "reason": "영업팀 요청"})
    assert ok.status_code == 200 and ok.json()["old"] == 7 and ok.json()["new"] == 5
    items, _ = _items(client)
    assert items["handoff_due_days"]["value"] == 5 and items["handoff_due_days"]["changed"] is True
    h = client.get(f"{BASE}/history", params={"key": "handoff_due_days"}, headers=H["ops"]).json()
    assert h[0]["old_value"] == 7 and h[0]["new_value"] == 5 and h[0]["actor"] == "head.kim" and h[0]["reason"] == "영업팀 요청"
    assert client.post(f"{url}/reset", headers=H["head"], json={}).status_code == 422                # 되돌릴 때도 이유
    r = client.post(f"{url}/reset", headers=H["head"], json={"reason": "처음 값으로"})
    assert r.status_code == 200 and r.json()["new"] == 7
    assert _items(client)[0]["handoff_due_days"]["changed"] is False
    assert client.post(f"{url}/reset", headers=H["head"], json={"reason": "또"}).status_code == 422   # 이미 처음 값
    assert [x["action"] for x in client.get(f"{BASE}/history", params={"key": "handoff_due_days"}, headers=H["head"]).json()] \
        == ["reset", "change"]


def test_value_checks(client):
    def put(key, value):
        return client.put(f"{BASE}/{key}", headers=H["head"], json={"value": value, "reason": "검사"}).status_code
    assert put("thank_you_send_time", "9시") == 422 and put("thank_you_send_time", "25:00") == 422
    assert put("business_hours_start", "19:00") == 422                              # 시작 < 끝
    assert put("custom_target_days", 8) == 422                                      # 목표 ≤ 최대(7)
    assert put("custom_max_days", 2) == 422                                         # 최대 < 목표(3)
    assert put("regular_weekday", "토") == 422
    assert put("holidays", ["2026-13-40"]) == 422
    assert put("exec_titles", []) == 422
    assert put("exclude_absentees", False) == 422                                   # 정책으로 고정된 값
    assert put("nope", 1) == 422
    assert put("decliner_answer_max_articles", 2) == 422                            # 답변 메일 관련 글은 최대 1편
    assert put("holidays", ["2026-10-09", "2026-10-03"]) == 200
    assert _items(client)[0]["holidays"]["value"] == ["2026-10-03", "2026-10-09"]   # 정렬·중복 제거
    assert put("decliner_answer", False) == 200
    client.post(f"{BASE}/holidays/reset", headers=H["head"], json={"reason": "정리"})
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
    rej = client.post(f"{BASE}/change-requests/{r2}/reject", headers=H["head"], json={"note": "유지"})
    assert rej.json()["status"] == "rejected" and _items(client)[0]["exec_titles"]["value"] == ["대표", "대표이사", "이사"]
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
    return next(d for d in client.get("/api/drafts", params={"kind": "custom", "event_id": "E01"}, headers=H["ops"]).json()
                if d["status"] == "ready" and not d["sent_at"])


def test_recheck_adds_only_the_freed_person_and_leaves_others(client, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")                                   # 행사 다음 날: 기한(7/16) 전
    target = _pick_custom(client)
    before = {d["id"]: (d["version"], d["status"]) for d in client.get("/api/drafts", params={"event_id": "E01"}, headers=H["ops"]).json()}
    _drop_draft(target["id"])                                                        # '사유가 풀리기 전'에는 이 사람 초안이 없던 상태
    assert client.post("/api/consent/recheck", params={"event_id": "E01"}, headers=H["sales"]).status_code == 403
    r = client.post("/api/consent/recheck", params={"event_id": "E01"}, headers=H["ops"]).json()
    assert [(d["participant_id"], d["kind"]) for d in r["new_drafts"]] == [(target["participant_id"], "custom")]   # 그 사람만 새로
    assert r["new_drafts"][0]["status"] == "ready"
    after = {d["id"]: (d["version"], d["status"]) for d in client.get("/api/drafts", params={"event_id": "E01"}, headers=H["ops"]).json()}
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


def test_excluded_people_are_not_counted_as_missing_thank_you(client, monkeypatch):
    from sqlalchemy import text
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    ev = lambda: next(e for e in client.get("/api/thank-you/monitor", params={"event_id": "E01"}, headers=H["ops"]).json())
    base = ev()
    ty = next(d for d in client.get("/api/drafts", params={"kind": "thank_you", "event_id": "E01"}, headers=H["ops"]).json()
              if d["status"] != "excluded" and not d["sent_at"])
    with _db().begin() as c:
        c.execute(text("UPDATE drafts SET status='excluded', reasons='[\"이미 보냄\"]'::jsonb WHERE id=:i"), {"i": ty["id"]})
    now = ev()
    assert now["missing"] == base["missing"] and now["excluded"] == base["excluded"] + 1       # 누락이 아니라 제외로 센다
    assert not any("초안이 없음" in i for i in now["issues"]) or base["missing"] > 0
    _drop_draft(ty["id"])                                                            # 진짜 누락(초안 자체가 없음)은 그대로 잡힌다
    assert ev()["missing"] == base["missing"] + 1
    client.post("/api/consent/recheck", params={"event_id": "E01"}, headers=H["head"])   # 다시 만들어 둔다


# --- 연락 기준 값이 실제 규칙에 반영된다 (FR-105 ③) -----------------------------------
def test_changed_criteria_reach_schedule_and_answer_switch(client, monkeypatch):
    from datetime import date
    from app.modules.communications import schedule
    ev = date(2026, 7, 9)                                                           # 행사일(목)
    base_ty, base_dl, base_c = schedule.scheduled_send_at(ev), schedule.custom_deadline_at(ev), schedule.custom_target_at(ev)
    assert (base_ty.hour, base_ty.minute) == (9, 0) and base_dl.hour == 18 and date(2026, 10, 9) in schedule.HOLIDAYS

    def put(key, value):
        r = client.put(f"{BASE}/{key}", headers=H["head"], json={"value": value, "reason": "반영 확인"})
        assert r.status_code == 200, r.text
    put("thank_you_send_time", "10:30")
    put("approval_alert_time", "10:00")
    put("custom_max_days", 5)
    put("business_hours_end", "17:00")
    put("custom_target_days", 2)
    put("holidays", ["2026-07-10"])                                                  # 행사 다음 날을 쉬는 날로
    ty = schedule.scheduled_send_at(ev)
    assert (ty.date(), ty.hour, ty.minute) == (date(2026, 7, 13), 10, 30)           # 7/10 휴일 → 다음 영업일 월요일
    assert (schedule.approval_alert_at(ty).hour, schedule.approval_alert_at(ty).minute) == (10, 0)
    dl = schedule.custom_deadline_at(ev)
    assert (dl.date(), dl.hour) == (date(2026, 7, 14), 17)
    assert schedule.custom_target_at(ev).date() == date(2026, 7, 14)                # 휴일 7/10 건너뛴 영업일 2일째
    assert date(2026, 10, 9) not in schedule.HOLIDAYS                               # 목록을 통째로 바꿈
    for key in ("thank_you_send_time", "approval_alert_time", "custom_max_days", "business_hours_end",
                "custom_target_days", "holidays"):
        assert client.post(f"{BASE}/{key}/reset", headers=H["head"], json={"reason": "원복"}).status_code == 200
    assert (schedule.scheduled_send_at(ev), schedule.custom_deadline_at(ev), schedule.custom_target_at(ev)) == (base_ty, base_dl, base_c)

    # 미동의자 질문 답변을 끄면 새로 만드는 답변 초안이 없다
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    put("decliner_answer", False)
    r = client.post("/api/drafts/generate", headers=H["head"], json={"kind": "custom", "event_id": "E01"})
    assert r.status_code == 200, r.text
    live = [d for d in client.get("/api/drafts", params={"kind": "answer", "event_id": "E01"}, headers=H["ops"]).json()
            if d["status"] != "excluded" and not d["sent_at"]]
    assert live == []
    assert client.post(f"{BASE}/decliner_answer/reset", headers=H["head"], json={"reason": "원복"}).status_code == 200
    client.post("/api/drafts/generate", headers=H["head"], json={"kind": "custom", "event_id": "E01"})
    assert [d for d in client.get("/api/drafts", params={"kind": "answer", "event_id": "E01"}, headers=H["ops"]).json()
            if d["status"] != "excluded"]                                            # 켜면 다시 생김
    items, _ = _items(client)
    assert items["thank_you_send_time"]["applied"] is True and items["reply_business_days"]["applied"] is False
    assert items["regular_weekday"]["editable"] is False


def test_approval_rechecks_consent(client, monkeypatch):
    """FR-099 승인할 때도 다시 검사: 초안을 만든 뒤 수신 동의가 거부로 바뀌면 승인되지 않고 사유가 남는다."""
    from sqlalchemy import text
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    d = _pick_custom(client)
    with _db().begin() as c:
        row = c.execute(text("SELECT consent_status FROM consent_records WHERE participant_id=:p AND event_id='E01'"),
                        {"p": d["participant_id"]}).first()
        c.execute(text("UPDATE consent_records SET consent_status='opted_out' WHERE participant_id=:p AND event_id='E01'"), {"p": d["participant_id"]})
    try:
        r = client.post(f"/api/drafts/{d['id']}/approve", headers=H["head"])
        assert r.status_code == 409 and "수신 미동의" in r.text
        b = client.post("/api/drafts/approve-batch", headers=H["head"], json={"kind": "custom", "event_id": "E01", "draft_ids": [d["id"]]}).json()
        assert b.get("approved", 0) == 0 and b["recheck_failed"] == 1
        got = client.get(f"/api/drafts/{d['id']}", headers=H["ops"]).json()
        assert got["approved_at"] is None and any("수신 미동의" in x for x in got["reasons"])
    finally:
        with _db().begin() as c:
            c.execute(text("UPDATE consent_records SET consent_status=:s WHERE participant_id=:p AND event_id='E01'"), {"s": row[0], "p": d["participant_id"]})


def test_answer_mails_are_approved_one_by_one(client, monkeypatch):
    """FR-199 답변 메일은 한 통씩 승인: 일괄 승인에서는 승인되지 않고 '한 통씩 확인' 목록으로 나온다."""
    from sqlalchemy import text
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    drafts = [d for d in client.get("/api/drafts", params={"kind": "answer", "event_id": "E01"}, headers=H["ops"]).json()
              if d["status"] != "excluded" and not d["sent_at"]]
    assert drafts, "demo data has answer drafts"
    target = drafts[0]
    with _db().begin() as c:                                                         # 데모에는 답이 없어 '답변 필요'라서, 답이 달린 상태로 둔다
        c.execute(text("UPDATE drafts SET status='ready', approved_by=NULL, approved_at=NULL WHERE id=:i"), {"i": target["id"]})
    try:
        b = client.post("/api/drafts/approve-batch", headers=H["head"], json={"kind": "answer", "event_id": "E01"}).json()
        assert b.get("approved", 0) == 0 and target["id"] in b["individual_draft_ids"]
        one = client.post(f"/api/drafts/{target['id']}/approve", headers=H["head"])
        assert one.status_code == 200 and one.json()["approved_by"] == "head.kim"
    finally:
        with _db().begin() as c:
            c.execute(text("UPDATE drafts SET status=:s, approved_by=NULL, approved_at=NULL WHERE id=:i"),
                      {"s": target["status"], "i": target["id"]})
