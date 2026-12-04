"""상단바 검색·알림."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_b_api import H, client  # noqa: E402,F401


def _search(client, q, role="ops"):
    return client.get("/api/search", params={"q": q}, headers=H[role]).json()


def test_search_participants_events_mails_with_masked_email(client):
    assert _search(client, "가")["too_short"] is True
    person = client.get("/api/participants", headers={"X-Role": "ops", "X-User": "ops.lee"}).json()[0]
    r = _search(client, person["name"])
    assert any(p["participant_id"] == person["participant_id"] for p in r["participants"]["items"])
    assert all("***@" in p["email"] or p["email"] == "이메일 없음" for p in r["participants"]["items"])
    assert person["email"] not in str(r)                                              # 원본 이메일은 나가지 않는다
    assert any(p["participant_id"] == person["participant_id"] for p in _search(client, person["email"])["participants"]["items"])
    ev = _search(client, "인사이트")
    assert ev["events"]["items"] and all("인사이트" in e["name"] for e in ev["events"]["items"])
    mails = _search(client, "감사")["mails"]
    assert mails["total"] >= len(mails["items"]) > 0 and all(m["status"] != "excluded" for m in mails["items"])
    assert _search(client, "존재하지않는검색어")["participants"]["total"] == 0


def test_sales_search_is_limited_to_handed_off_participants(client):
    client.post("/api/sales/handoffs/build", headers=H["ops"])
    handed = {h["participant_id"] for h in client.get("/api/sales/handoffs", headers=H["sales"]).json()}
    r = _search(client, "대표", "sales")
    assert r["events"]["total"] == 0 and r["mails"]["total"] == 0
    assert all(p["participant_id"] in handed for p in r["participants"]["items"])
    assert r["participants"]["total"] <= _search(client, "대표", "head")["participants"]["total"]
    assert client.get("/api/search", params={"q": "대표"}).status_code == 401


def test_notifications_are_role_specific_and_positive(client):
    keys = {}
    for role in ("head", "ops", "sales"):
        n = client.get("/api/notifications", headers=H[role]).json()
        assert n["count"] == len(n["items"]) and all(i["count"] > 0 and i["href"].startswith("/") for i in n["items"])
        keys[role] = {i["key"] for i in n["items"]}
    assert not keys["sales"] & {"approval_pending", "thank_you_late", "contact_check"}
    assert "thank_you_late" in keys["head"] and "thank_you_late" in keys["ops"] and "handoff_new" in keys["sales"]
    assert "approval_pending" not in keys["ops"]
