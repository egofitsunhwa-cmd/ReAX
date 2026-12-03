"""맞춤 연락·답변 메일·정기 콘텐츠·뉴스레터 (FR-064~085, 메일 정책 v1.0 §2·3.2~3.6)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_b_api import H, client  # noqa: E402,F401  (같은 테스트 DB·픽스처 사용)


def _drafts(client, **params):
    return client.get("/api/drafts", params=params, headers=H["ops"]).json()


def test_custom_and_answer_split_by_consent_and_schedule(client):
    """정책 §2·3.2·3.3: 동의자는 질문이 없어도 맞춤 연락, 미동의 질문자는 답변 메일(서비스 소개 없음). 일정은 영업일 3일째 09:00, 기한 7일."""
    custom = [d for d in _drafts(client, kind="custom", event_id="E01") if d["status"] != "excluded"]
    answer = [d for d in _drafts(client, kind="answer", event_id="E01") if d["status"] != "excluded"]
    assert custom and answer
    assert any("남겨 주신 질문" not in d["body"] for d in custom)                      # 질문이 없어도 보낸다
    assert all("이음 진단" not in d["body"] and "이음 캠프" not in d["body"] for d in answer)   # FR-099·199
    assert all(d["body"].count("https://") <= 1 for d in answer)                       # FR-102
    assert {d["scheduled_send_at"] for d in custom + answer} == {"2026-07-14T09:00:00+09:00"}   # 7/9(목) +3영업일
    assert {d["deadline_at"] for d in custom + answer} == {"2026-07-16T18:00:00+09:00"}          # 행사 후 7일 (FR-070)
    ids = [d["participant_id"] for d in custom + answer]
    assert len(ids) == len(set(ids))                                                   # 행사마다 한 통 (FR-073)


def test_batch_approval_expiry_and_send(client, monkeypatch):
    body = {"kind": "custom", "event_id": "E01"}
    assert client.post("/api/drafts/approve-batch", headers=H["ops"], json=body).status_code == 403   # 승인은 본부장
    late = client.post("/api/drafts/approve-batch", headers=H["head"], json=body).json()              # 기준일 10/1 = 7일 지남
    assert late.get("approved", 0) == 0 and late["expired"] > 0
    monkeypatch.setenv("REAX_AS_OF", "2026-07-15")                                      # 예정일(7/14) 지남, 기한(7/16) 전
    st = client.get("/api/drafts/batch/status", params=body, headers=H["ops"]).json()
    assert st["unapproved"] > 0 and st["approval_alert_due"] is True and st["delay"].get("승인 지연")
    assert client.post("/api/drafts/virtual-send-batch", headers=H["head"], json=body).json().get("sent", 0) == 0   # 자동 승인 없음
    a = client.post("/api/drafts/approve-batch", headers=H["head"], json=body).json()
    assert a["approved"] > 0
    s = client.post("/api/drafts/virtual-send-batch", headers=H["head"], json=body).json()
    assert s["sent"] == a["approved"] and s["virtual"] is True
    assert client.post("/api/drafts/virtual-send-batch", headers=H["head"], json=body).json().get("sent", 0) == 0   # 한 통은 한 번만
    # 승인 안 된 초안이 기한(7/16 18:00)을 넘기면 보내지 않고 담당자 확인으로 남는다
    monkeypatch.setenv("REAX_AS_OF", "2026-07-20")
    st2 = client.get("/api/drafts/batch/status", params=body, headers=H["ops"]).json()
    assert st2["expired"] == st2["unsent"] and any("행사 후 7일이 지나" in i for i in st2["issues"]) or st2["unsent"] == 0


def test_repeat_contact_is_blocked_and_history_shows_it(client, monkeypatch):
    """FR-071·075: 다른 행사 개별 연락을 보냈고 회신 기록이 없으면 새 개별 연락은 막고 사유를 남긴다."""
    monkeypatch.setenv("REAX_AS_OF", "2026-07-15")
    e2 = {a["participant_id"] for a in client.get("/api/events/E02/attendees", headers=H["ops"]).json()}
    sent_any = False
    for kind in ("custom", "answer"):                                                  # E01 에서 E02 에도 온 사람에게 개별 연락을 한 통 보낸다
        ids = [d["id"] for d in _drafts(client, kind=kind, event_id="E01") if d["participant_id"] in e2 and d["status"] == "ready"]
        for i in ids:
            client.post(f"/api/drafts/{i}/approve", headers=H["head"])
        if ids:
            r = client.post("/api/drafts/virtual-send-batch", headers=H["head"], json={"kind": kind, "event_id": "E01", "draft_ids": ids}).json()
            sent_any = sent_any or r.get("sent", 0) + r.get("already_sent", 0) > 0
    assert sent_any
    monkeypatch.setenv("REAX_AS_OF", "2026-07-22")
    r = client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "custom", "event_id": "E02"}).json()
    blocked = [d for kind in ("custom", "answer") for d in _drafts(client, kind=kind, event_id="E02")
               if any(x.startswith("반복 연락 제한") for x in d["reasons"])]
    assert blocked and any(d["status"] == "blocked" for d in blocked), r                # 답변이 필요한 초안에도 사유는 남는다
    blocked = [d for d in blocked if d["status"] == "blocked"]
    h = client.get(f"/api/participants/{blocked[0]['participant_id']}/contact-history", headers=H["ops"]).json()
    assert h["repeat_blocked"] is True and h["individual_contacts_sent"] >= 1 and h["reply_tracking"] is False
    assert any(m["sent_at"] for m in h["mails"]) and "questions" in h
    assert client.get("/api/participants/00000000-0000-0000-0000-000000000000/contact-history", headers=H["ops"]).status_code == 404
    assert client.post(f"/api/drafts/{blocked[0]['id']}/approve", headers=H["head"]).status_code == 409   # 막힌 초안은 승인 불가


def test_subscribers_get_newsletter_only_and_same_day_is_merged(client):
    """정책 §2·3.5·3.6: 행사 명단 밖 구독자는 뉴스레터만. 첫째 월요일, 같은 날 정기 콘텐츠와는 한 통으로."""
    assert client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "newsletter", "issue_date": "2026-11-09"}).status_code == 422
    assert client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-11-02"}).status_code == 200
    regular = [d for d in _drafts(client, kind="regular", issue_date="2026-11-02")]
    assert all(d["participant_id"] is not None for d in regular if d["status"] != "excluded")        # 구독자 몫 정기 콘텐츠 없음
    n = client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "newsletter", "issue_date": "2026-11-02"}).json()
    news = [d for d in _drafts(client, kind="newsletter", issue_date="2026-11-02")]
    assert news
    live_news = [d for d in news if d["status"] != "excluded"]
    assert len({d["participant_id"] or d["id"] for d in live_news}) == len(live_news)
    merged_emails = {d["participant_id"] for d in regular if d["status"] != "excluded"}
    assert not any(d["participant_id"] in merged_emails for d in live_news)           # 정기 콘텐츠를 받는 사람은 뉴스레터를 따로 받지 않는다
    if live_news:
        assert {d["scheduled_send_at"] for d in live_news} == {"2026-11-02T09:00:00+09:00"}
        assert len({d["body"].split("\n\n", 1)[1] for d in live_news}) == 1            # 모두 같은 내용 (호칭 줄만 다름)


def test_biweekly_cadence_is_enforced(client):
    """FR-077: 이미 만든 회차와 14일 미만이면 새 회차를 만들지 않는다. 같은 회차 재생성·14일 이상 간격은 허용."""
    assert client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-12-14"}).status_code == 200
    near = client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-12-21"})
    assert near.status_code == 422 and "2주에 한 번만" in near.json()["detail"]
    assert client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-12-14"}).status_code == 200
    assert client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-12-28"}).status_code == 200


def test_content_delivery_history(client):
    """FR-085: 참가자별·글별 전달 이력. 이메일은 내보내지 않고, 보냈는지는 가상 발송 여부."""
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-10-05"})
    d = next(x for x in _drafts(client, kind="regular", issue_date="2026-10-05") if x["status"] == "ready" and x["article_ids"])
    rows = client.get(f"/api/participants/{d['participant_id']}/deliveries", headers=H["ops"]).json()
    mine = [r for r in rows if r["draft_id"] == d["id"]]
    assert {r["article_id"] for r in mine} == set(d["article_ids"]) and all(r["sent"] is False and r["title"] for r in mine)
    assert all(r["recipient_email"] is None for r in rows)
    by_article = client.get(f"/api/content/articles/{d['article_ids'][0]}/deliveries", headers=H["ops"]).json()
    assert any(r["participant_id"] == d["participant_id"] for r in by_article)
    h = client.get(f"/api/participants/{d['participant_id']}/contact-history", headers=H["ops"]).json()
    assert h["deliveries"]


def test_legacy_approvals_are_recorded_in_approval_history(client):
    """FR-120: 메일 초안 화면(기존 승인 API)에서 한 승인도 승인 큐의 승인 이력에 남는다."""
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "custom", "event_id": "E04"})
    d = next(x for x in _drafts(client, kind="custom", event_id="E04") if x["status"] == "ready" and not x["approved_at"])
    assert client.post(f"/api/drafts/{d['id']}/approve", headers=H["head"]).status_code == 200
    logs = client.get("/api/approvals/logs", headers=H["head"]).json()
    logs = logs if isinstance(logs, list) else logs.get("items", logs)
    assert any(x["draft_id"] == d["id"] and x["action"] == "approve" and x["actor"] for x in logs)


def test_thank_you_send_summary_counts_by_event(client, monkeypatch):
    """대시보드: 행사별 감사 메일 건수와 발송률. 대상 = 발송 예정이 지난 행사의 참석자, 미발송 = 대상 - 발송."""
    assert client.get("/api/thank-you/summary", headers=H["sales"]).status_code == 403
    monkeypatch.setenv("REAX_AS_OF", "2026-10-01")
    r = client.get("/api/thank-you/summary", headers=H["ops"]).json()
    due = [e for e in r["events"] if e["due"]]
    assert due and all(e["unsent"] == e["target"] - e["sent"] and e["missing"] <= e["unsent"] for e in r["events"])
    t = r["total"]
    assert t["target"] == sum(e["target"] for e in due) and t["sent"] == sum(e["sent"] for e in due)
    assert t["sent_rate"] + t["unsent_rate"] == 100 and t["sent_rate"] == round(t["sent"] * 100 / t["target"])
    attended = {a["participant_id"] for a in client.get("/api/events/E01/attendees", headers=H["ops"]).json()}
    e1 = next(e for e in r["events"] if e["event_id"] == "E01")
    assert e1["target"] + e1["excluded"] == len(attended)                              # 참석자 전원이 대상
    monkeypatch.setenv("REAX_AS_OF", "2026-07-09")                                     # E01 행사 당일: 아직 보낼 때가 아니다
    early = client.get("/api/thank-you/summary", headers=H["ops"]).json()
    assert early["total"]["target"] == 0 and early["total"]["sent_rate"] is None


def test_email_change_does_not_create_second_event_mail(client):
    """동일인 병합 등으로 이메일이 바뀌어도 같은 행사에 감사 메일이 두 통 생기지 않고, 발송 집계도 사람 기준이다."""
    from app.db.orm import session_factory
    from sqlalchemy import text
    drafts = _drafts(client, kind="thank_you", event_id="E01")
    sent = next((d for d in drafts if d["sent_at"]), None)
    pending = next(d for d in drafts if not d["sent_at"] and d["status"] == "ready")
    picked = [x for x in (sent, pending) if x]
    with session_factory()() as db:                                 # 초안의 받는 주소를 예전 것으로 바꿔 '이메일이 바뀐 상황'을 만든다
        for d in picked:
            db.execute(text("update drafts set recipient_email = 'old-' || recipient_email where id = :i"), {"i": d["id"]})
        db.commit()
    before = client.get("/api/thank-you/summary", headers=H["ops"]).json()
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E01"})
    after_drafts = _drafts(client, kind="thank_you", event_id="E01")
    for d in picked:
        assert sum(1 for x in after_drafts if x["participant_id"] == d["participant_id"]) == 1
    again = next(x for x in after_drafts if x["id"] == pending["id"])
    assert again["approved_at"] is None                              # 받는 주소가 바뀌면 다시 승인
    after = client.get("/api/thank-you/summary", headers=H["ops"]).json()
    assert after["total"]["sent"] == before["total"]["sent"] and after["total"]["target"] == before["total"]["target"]


def test_past_thank_you_history_from_event_list(client, monkeypatch):
    """원본 행사 목록의 감사 메일 발송일: 보낸 행사는 발송으로 세고 다시 보내지 않으며, 못 보낸 행사만 남는다."""
    from pathlib import Path
    from app.db.orm import session_factory
    from app.modules.communications.history import load_history
    from sqlalchemy import text
    monkeypatch.setenv("REAX_AS_OF", "2026-10-01")
    f = next((Path(__file__).resolve().parents[2] / "data" / "raw" / "가상데이터").glob("00_행사목록*.xlsx"))
    try:
        with session_factory()() as db:
            assert load_history(db, f) == {"sent": 4, "not_sent": 2}
            assert load_history(db, f) == {"sent": 4, "not_sent": 2}                     # 다시 읽어도 같다
        r = client.get("/api/thank-you/summary", headers=H["ops"]).json()
        by = {e["event_id"]: e for e in r["events"]}
        assert (by["E02"]["past_sent_on"], by["E02"]["past_lag_days"], by["E02"]["unsent"]) == ("2026-07-28", 5, 0)
        assert by["E03"]["past_sent_on"] is None and by["E05"]["past_sent_on"] is None
        assert r["total"]["past_sent"] == sum(by[e]["target"] for e in ("E01", "E02", "E04", "E06"))
        assert r["total"]["sent_rate"] + r["total"]["unsent_rate"] == 100
        gen = client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E02"}).json()
        left = [d for d in _drafts(client, kind="thank_you", event_id="E02") if not d["sent_at"]]
        assert left and all(d["status"] == "excluded" and "과거에 이미 보낸" in d["reasons"][0] for d in left), gen
        v = client.post("/api/thank-you/E02/virtual-send", headers=H["head"]).json()
        assert v.get("sent", 0) == 0
        m = next(x for x in client.get("/api/thank-you/monitor", headers=H["ops"]).json() if x["event_id"] == "E02")
        assert m["state"] == "과거 발송" and not m["issues"] and m["missing"] == 0
    finally:
        with session_factory()() as db:
            db.execute(text("delete from event_mail_history"))
            db.commit()
