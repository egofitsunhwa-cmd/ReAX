"""발송 제외 목록 API (FR-106 ②): 승인 큐 행사 묶음의 '제외 N명 → 사람별 사유'."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_b_api import H, client  # noqa: E402,F401  (같은 테스트 DB·픽스처 사용)

from app.modules.consent import reasons as R  # noqa: E402

URL = "/api/consent/exclusions"


def _get(client, role="ops", **params):
    return client.get(URL, params=params, headers=H[role])


def test_shape_and_counts_add_up(client):
    r = _get(client, kind="custom", event_id="E01")
    assert r.status_code == 200
    d = r.json()
    assert d["event_id"] == "E01" and d["kind"] == "custom" and d["kind_label"] == "맞춤 연락"
    assert d["total"] == len(d["people"]) == sum(d["by_reason"].values()) and d["total"] > 0
    assert set(d["people"][0]) == {"participant_id", "name", "company", "job_title", "reason", "note", "rerouted_to"}
    assert set(d["by_reason"]) <= set(R.REASONS_BY_KIND["custom"])                    # 종류별로 쓸 수 있는 사유만
    assert all(p["reason"] in R.REASONS_BY_KIND["custom"] for p in d["people"])
    assert "email" not in str(d)                                                       # 이메일은 내보내지 않는다


def test_matches_who_actually_gets_a_draft(client, monkeypatch):
    """제외 목록의 사람은 살아 있는 초안이 없고, 초안이 있는 사람은 제외 목록에 없다 (생성 판단과 어긋나지 않는다).
    기한(행사 후 7일) 안인 날로 맞춰 본다 — 기한이 지나면 만들어 둔 초안도 '기한 지남'으로 제외 목록에 든다."""
    from app.modules.consent import install as I
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    was = I.installed()
    I.install()                                                                        # 영업팀에 넘어간 고객 보류까지 같은 판단으로
    try:
        assert client.post("/api/drafts/generate", headers=H["head"], json={"kind": "custom", "event_id": "E01"}).status_code == 200
        _consistent(client)
    finally:
        I.uninstall()
        if was:
            I.install()


def _consistent(client):
    for kind in ("custom", "answer"):
        ex = {p["participant_id"] for p in _get(client, kind=kind, event_id="E01").json()["people"]}
        live = {d["participant_id"] for d in client.get("/api/drafts", params={"kind": kind, "event_id": "E01"}, headers=H["ops"]).json()
                if d["status"] != "excluded"}
        assert live and not (live & ex), kind


def test_thank_you_excludes_only_absentees_and_decliners_are_rerouted(client):
    ty = _get(client, kind="thank_you", event_id="E01").json()
    assert ty["total"] > 0 and set(ty["by_reason"]) <= {R.ABSENT, R.BAD_CONTACT, R.ALREADY_SENT}
    attendees = client.get("/api/events/E01/attendees", headers=H["ops"]).json()
    everyone = _get(client, kind="custom", event_id="E01").json()
    rerouted = [p for p in everyone["people"] if p["rerouted_to"]]
    assert all(p["reason"] == R.DECLINED and p["rerouted_to"] == "answer" and "답변 메일" in (p["note"] or "") for p in rerouted)
    assert any(p["reason"] == R.DECLINED and p["rerouted_to"] is None and "감사 메일만" in (p["note"] or "") for p in everyone["people"])
    assert len(attendees) > 0


def test_answer_list_excludes_consenters_and_reroutes_nobody(client):
    a = _get(client, kind="answer", event_id="E01").json()
    assert set(a["by_reason"]) <= set(R.REASONS_BY_KIND["answer"])
    assert all(p["rerouted_to"] is None for p in a["people"])                          # 동의자는 맞춤 연락으로 가므로 목록에 넣지 않는다
    cust_ok = {d["participant_id"] for d in client.get("/api/drafts", params={"kind": "custom", "event_id": "E01"}, headers=H["ops"]).json()
               if d["status"] != "excluded"}
    assert not ({p["participant_id"] for p in a["people"]} & cust_ok)


def test_issue_kinds_use_issue_date(client):
    r = _get(client, kind="newsletter", issue_date="2026-08-03")
    assert r.status_code == 200 and r.json()["event_id"] is None and r.json()["issue_date"] == "2026-08-03"
    assert set(r.json()["by_reason"]) <= set(R.REASONS_BY_KIND["newsletter"])
    assert _get(client, kind="regular", issue_date="2026-07-13").status_code == 200
    assert _get(client, kind="newsletter").status_code == 422                          # 회차 없음


def test_permissions_and_bad_input(client):
    assert _get(client, "sales", kind="custom", event_id="E01").status_code == 403    # 영업팀은 못 본다
    assert _get(client, "head", kind="custom", event_id="E01").status_code == 200
    assert _get(client, kind="custom", event_id="NOPE").status_code == 404
    assert _get(client, kind="bogus", event_id="E01").status_code == 422
    assert _get(client, kind="custom").status_code == 422                              # 행사 메일은 event_id 필요


def test_past_deadline_is_listed_after_seven_days(client, monkeypatch):
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    early = _get(client, kind="custom", event_id="E01").json()["by_reason"]
    monkeypatch.setenv("REAX_AS_OF", "2026-07-20")                                     # 행사(7/9) 후 7일(7/16 18:00) 지남
    late = _get(client, kind="custom", event_id="E01").json()
    assert R.PAST_DEADLINE not in early and late["by_reason"].get(R.PAST_DEADLINE, 0) > 0


def test_handed_off_customers_are_held_not_excluded(client, monkeypatch):
    """영업팀에 넘어간 고객의 맞춤·답변 메일은 '제외'가 아니라 '보류': 제외 목록에는 없고 held 로 나오며 초안은 그대로 있다."""
    from app.modules.consent import install as I
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    was = I.installed()
    I.install()
    try:
        c = _get(client, kind="custom", event_id="E01").json()
        assert c["held_total"] == len(c["held"]) > 0
        assert all(h["hold"] == "보류 · 영업팀에 넘어감" for h in c["held"])
        assert "영업팀에 넘어감" not in c["by_reason"] and not ({h["participant_id"] for h in c["held"]} & {p["participant_id"] for p in c["people"]})
        live = {d["participant_id"]: d for d in client.get("/api/drafts", params={"kind": "custom", "event_id": "E01"}, headers=H["ops"]).json()
                if d["status"] != "excluded"}
        assert all(h["participant_id"] in live for h in c["held"])                       # 보류인 사람의 초안은 평소처럼 있다(승인 쪽이 잡는다)
        assert client.post("/api/drafts/generate", headers=H["head"], json={"kind": "custom", "event_id": "E01"}).status_code == 200
        again = {d["participant_id"] for d in client.get("/api/drafts", params={"kind": "custom", "event_id": "E01"}, headers=H["ops"]).json()
                 if d["status"] != "excluded"}
        assert {h["participant_id"] for h in c["held"]} <= again                         # 다시 만들어도 제외로 바뀌지 않는다
        assert _get(client, kind="thank_you", event_id="E01").json()["held_total"] == 0     # 감사 메일은 보류하지 않는다
        rules = {r["kind"]: r for r in client.get("/api/contact-criteria/rules", headers=H["ops"]).json()["rules"]}
        assert rules["custom"]["holds"] == ["보류 · 영업팀에 넘어감"] and "영업팀에 넘어감" not in rules["custom"]["reasons"]
        assert rules["regular"]["holds"] == [] and rules["thank_you"]["holds"] == []
    finally:
        I.uninstall()
        if was:
            I.install()
