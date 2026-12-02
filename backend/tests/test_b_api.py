"""B 파트 API 통합 테스트 (테스트 전용 PostgreSQL, 가상데이터).

  export TEST_DATABASE_URL=postgresql+psycopg://USER:PW@127.0.0.1:5432/reax_test
  python -m pytest backend/tests -q
"""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]
os.environ["REAX_DISABLE_LLM"] = "1"          # 테스트는 실제 LLM을 부르지 않는다 (.env 자동 로드 방지)
TEST_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL(테스트 전용 PostgreSQL DB)이 필요합니다")

H = {r: {"X-Role": r, "X-User": u} for r, u in (("head", "head.kim"), ("ops", "ops.lee"), ("sales", "sales.park"))}


@pytest.fixture(scope="module")
def client():
    """테스트 전용 DB를 비우고 A의 seed → B 데모(E01)를 만든 뒤 API를 띄운다. DB 이름에 'test'가 있어야 한다."""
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

    from app.db import b_models  # noqa: F401
    from app.db.orm import get_db
    from app.db.schema import events
    from app.main import app
    from app.modules.communications import service as comm
    from app.modules.content import service as content
    from app.modules.participants.b_view import ParticipantView
    from app.modules.sales import service as sales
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
        sales.build_handoffs(db, src, "E01")

    def override():
        with S() as db:
            yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    eng.dispose()


def test_role_header_required(client):
    assert client.get("/api/content/articles").status_code == 422
    assert client.get("/api/content/articles", headers={"X-Role": "guest"}).status_code == 401


def test_article_search_and_period(client):
    r = client.get("/api/content/articles", params={"q": "규정"}, headers=H["sales"]).json()
    assert r and all("규정" in a["title"] or "규정" in a["topic"] for a in r)
    r = client.get("/api/content/articles", params={"date_from": "2026-09-01", "date_to": "2026-09-30"}, headers=H["ops"]).json()
    assert len(r) == 10


def test_article_register_and_future_date_needs_check(client):
    r = client.post("/api/content/articles", headers=H["ops"], json={
        "title": "미래 글", "topic": "AI 도입 우선순위", "audience": "경영진", "channel": "블로그",
        "url": "https://x.example", "published_at": "2026-12-31"})
    assert r.status_code == 201 and r.json()["status"] == "needs_check"          # FR-194
    assert client.post("/api/content/articles", headers=H["sales"], json={}).status_code in (403, 422)


def test_interest_detail_and_edit_history(client):
    rows = client.get("/api/interests", params={"event_id": "E01"}, headers=H["ops"]).json()
    target = next(r for r in rows if r["primary_topic"] != "교육 효과 측정")
    url = f"/api/interests/{target['participant_id']}/E01"
    r = client.patch(url, headers=H["ops"], json={"primary_topic": "교육 효과 측정", "note": "통화로 확인"})
    assert r.status_code == 200 and r.json()["primary_topic"] == "교육 효과 측정"
    d = client.get(url, headers=H["head"]).json()
    assert d["edits"][0]["after"] == "교육 효과 측정" and d["edited_by"] == "ops.lee"   # FR-043
    assert client.patch(url, headers=H["ops"], json={"primary_topic": "없는 주제"}).status_code == 422


def test_sales_sees_only_handoff_interests(client):
    rows = client.get("/api/interests", params={"event_id": "E01"}, headers=H["ops"]).json()
    handed = {h["participant_id"] for h in client.get("/api/sales/handoffs", headers=H["sales"]).json()}
    other = next(r for r in rows if r["participant_id"] not in handed)
    assert client.get(f"/api/interests/{other['participant_id']}/E01", headers=H["sales"]).status_code == 403
    assert client.get("/api/interests", headers=H["sales"]).status_code == 403


def test_drafts_forbidden_for_sales(client):
    assert client.get("/api/drafts", headers=H["sales"]).status_code == 403


def test_preview_recombines_personal_info(client):
    d = client.get("/api/drafts", params={"kind": "thank_you"}, headers=H["ops"]).json()[0]
    assert "{{호칭}}" in d["body"]
    p = client.get(f"/api/drafts/{d['id']}/preview", headers=H["ops"]).json()
    assert "{{" not in p["body"] and "님" in p["to"] and p["from"].startswith("이음러닝 마케팅본부장")
    assert len(p["links"]) == 2                                                     # FR-060·061


def test_edit_rechecks_policy_and_keeps_revisions(client):
    d = client.get("/api/drafts", params={"kind": "thank_you"}, headers=H["ops"]).json()[1]
    bad = d["body"].replace("감사합니다.", "지금 바로 확인해 보세요!!")
    r = client.patch(f"/api/drafts/{d['id']}", headers=H["ops"], json={"body": bad}).json()
    assert r["status"] == "blocked" and not r["policy"]["passed"]
    r = client.patch(f"/api/drafts/{d['id']}", headers=H["ops"], json={"body": d["body"].replace("감사합니다.", "이음진단 안내도 함께 드립니다.")}).json()
    assert "이음 진단" in r["body"] and r["status"] == "ready"                         # 제품명 자동 교정
    revs = client.get(f"/api/drafts/{d['id']}/revisions", headers=H["ops"]).json()
    assert [x["action"] for x in revs] == ["generate", "edit", "edit"]               # FR-193
    r = client.post(f"/api/drafts/{d['id']}/regenerate", headers=H["head"]).json()
    assert r["version"] == 4 and r["edited_by"] is None                              # FR-097


def test_answer_bank_flow_refreshes_needs_answer_drafts(client):
    d = next(x for x in client.get("/api/drafts", params={"kind": "custom", "status": "needs_answer"}, headers=H["ops"]).json())
    q = d["body"].split("“")[1].split("”")[0]
    assert client.post("/api/answers", headers=H["ops"], json={"question": q, "answer_text": "답변을 드려요."}).status_code == 422
    a = client.post("/api/answers", headers=H["sales"], json={"question": q, "answer_text": "담당 부서와 확인한 기준을 정리해 드립니다.",
                                                              "field_answer_by": "이운영"}).json()
    assert client.post(f"/api/answers/{a['id']}/approve", headers=H["ops"]).status_code == 403   # 승인은 본부장
    r = client.post(f"/api/answers/{a['id']}/approve", headers=H["head"]).json()
    assert r["refreshed_drafts"] >= 1 and r["resolved_interests"] >= 1               # 승인하면 관심사 화면의 '답변 필요' 항목도 내려간다
    from app.modules.content.service import normalize_text  # noqa: F401
    left = [i for i in client.get("/api/interests", headers=H["ops"]).json()
            if any(t["evidence"] == q for t in i["tags"]) and i["recommendation"]["answer_status"] == "담당자 답변 필요"]
    assert not left
    d2 = client.get(f"/api/drafts/{d['id']}", headers=H["ops"]).json()
    assert d2["status"] == "ready" and "이운영이 말씀드린" in d2["body"]               # FR-195·196


def test_regular_issue_rules(client):
    assert client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-10-06"}).status_code == 422
    r = client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-10-05"}).json()
    assert r["ready"] > 0
    drafts = client.get("/api/drafts", params={"kind": "regular", "status": "ready"}, headers=H["ops"]).json()
    emails = [d["participant_id"] or d["id"] for d in drafts]
    assert len(emails) == len(set(emails))                                          # FR-081 1인 1통
    assert all(len(d["article_ids"]) <= 3 for d in drafts)                           # FR-203
    # 같은 회차 재생성 후에도 결과 유지, 다음 회차에는 이미 보낸 글이 빠짐
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "regular", "issue_date": "2026-10-19"})
    later = client.get("/api/drafts", params={"kind": "regular", "issue_date": "2026-10-19"}, headers=H["ops"]).json()
    first = {d["participant_id"]: set(d["article_ids"]) for d in drafts}
    assert all(not (set(d["article_ids"]) & first.get(d["participant_id"], set())) for d in later)


def test_handoff_list_packet_and_results(client):
    hs = client.get("/api/sales/handoffs", headers=H["sales"]).json()
    assert hs and hs[0]["priority"] == "high"
    pk = client.get(f"/api/sales/handoffs/{hs[0]['id']}", headers=H["sales"]).json()["packet"]
    assert {"행사", "질문", "답변", "설문", "관심사", "과거 연락", "인계 근거"} <= set(pk)            # FR-212
    url = f"/api/sales/handoffs/{hs[0]['id']}/results"
    body = {"outcome": "견적 요청", "contacted_at": "2026-10-02", "memo": "30명 규모"}
    assert client.post(url, headers=H["ops"], json=body).status_code == 403                    # FR-176
    assert client.post(url, headers=H["sales"], json={**body, "promise_text": "견적서 발송"}).status_code == 422  # FR-142
    r = client.post(url, headers=H["sales"], json={**body, "promise_text": "견적서 발송", "promise_owner": "sales.park",
                                                   "promise_due": "2026-10-08"})
    assert r.status_code == 201 and r.json()["status_after"] == "견적 요청"
    assert len(client.get(url, headers=H["head"]).json()) == 1                                 # FR-144


def test_ops_can_flag_sales_request(client):
    h = client.get("/api/sales/handoffs", headers=H["ops"]).json()[-1]
    url = f"/api/sales/handoffs/{h['id']}/status"
    assert client.patch(url, headers=H["sales"], json={"status": "영업팀 요청"}).status_code == 403
    assert client.patch(url, headers=H["ops"], json={"status": "영업팀 요청", "note": "연락 누락"}).json()["status"] == "영업팀 요청"  # FR-214


def test_regenerating_same_content_does_not_add_revisions(client):
    d = client.get("/api/drafts", params={"kind": "thank_you"}, headers=H["ops"]).json()[2]
    before = client.get(f"/api/drafts/{d['id']}/revisions", headers=H["ops"]).json()
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E01"})
    after = client.get(f"/api/drafts/{d['id']}/revisions", headers=H["ops"]).json()
    assert len(after) == len(before) and client.get(f"/api/drafts/{d['id']}", headers=H["ops"]).json()["version"] == d["version"]


def test_interest_profile_run_get_and_permissions(client):
    assert client.get("/api/interest-profiles/00000000-0000-0000-0000-000000000000", headers=H["ops"]).status_code == 404
    stats = client.post("/api/interest-profiles/run", headers=H["ops"]).json()
    assert stats["created"] > 0 and stats["llm"] == 0
    rows = client.get("/api/interest-profiles", headers=H["head"]).json()
    pid = rows[0]["participant_id"]
    p = client.get(f"/api/interest-profiles/{pid}", headers=H["ops"]).json()
    assert p["taxonomy_version"] == "0.1" and p["interests"] and p["engagement"]["registrations"] >= 1
    for e in p["interests"]:
        for ev in e["evidence"]:
            assert ev["record_id"] and ev["quote"]
    dump = str(p)
    assert "@" not in dump                                                       # 이메일 없음
    again = client.post("/api/interest-profiles/run", headers=H["ops"]).json()
    assert again.get("created", 0) == 0                                          # 재실행은 중복 생성 없음
    total = len(client.get("/api/interest-profiles", headers=H["head"]).json())
    assert again["updated"] + again["skipped_unchanged"] == total               # 입력이 같은 사람은 건너뜀 (LLM 실패 상태는 재시도)
    assert again["skipped_unchanged"] > 0
    assert client.post("/api/interest-profiles/run", params={"force": True}, headers=H["ops"]).json()["updated"] == total
    detail = client.get(f"/api/participants/{pid}").json()                       # 회원 조회 API 응답에 관심사·근거 포함
    first = detail["interest_profile"]["interests"][0]
    assert first["evidence"] or first["inferred_basis"] or first["manually_set"]       # 근거 또는 담당자 지정 표시
    assert detail["interest_profile"]["participant_id"] == pid and detail["email"]
    assert client.post("/api/interest-profiles/run", headers=H["sales"]).status_code == 403
    assert client.get("/api/interest-profiles", headers=H["sales"]).status_code == 403


def test_new_applicants_get_interests_automatically(client):
    """명단에 새 신청자가 추가되면 업로드 직후 백그라운드에서 관심사·프로필이 만들어진다 (요구사항 FR-036~042)."""
    import glob
    import io
    import openpyxl
    path = glob.glob(str(ROOT / "data" / "raw" / "가상데이터" / "01_참가자명단_E01*.xlsx"))[0]
    wb = openpyxl.load_workbook(path)
    ws = wb.worksheets[0]
    ws.append(["신규가나", "(주)신규상사", "대표", "new.applicant01@newco.example",
               "사내 자료를 넣어도 되는지 기준이 있나요?", "참석", "동의"])
    ws.append(["신규다라", "(주)신규상사", "상무", "new.applicant02@newco.example", None, "불참", "동의"])
    buf = io.BytesIO()
    wb.save(buf)
    r = client.post("/api/events/E01/roster", files={"file": ("e01.xlsx", buf.getvalue(), "application/octet-stream")})
    assert r.status_code == 200 and r.json()["inserted"] == 2
    attendees = client.get("/api/events/E01/attendees").json()
    pid = next(a["participant_id"] for a in attendees if a["email"] == "new.applicant01@newco.example")
    detail = client.get(f"/api/participants/{pid}").json()                       # 백그라운드 작업은 응답 직후 끝난다
    prof = detail["interest_profile"]
    assert prof and prof["interests"][0]["interest_id"] == "INT-07" and prof["interests"][0]["role"] == "primary"
    assert prof["interests"][0]["evidence"][0]["quote"] == "사내 자료를 넣어도 되는지 기준이 있나요?"
    # 같은 명단을 다시 올리면 새로 분석하지 않는다
    again = client.post("/api/interest-profiles/run", params={"event_id": "E01"}, headers=H["ops"]).json()
    assert again.get("created", 0) == 0
    # interests 행사 단위 결과도 생성됨
    assert client.get(f"/api/interests/{pid}/E01", headers=H["ops"]).status_code == 200


def test_manual_edit_reflected_in_profile_and_unmet_questions(client):
    """FR-043 수정이 누적 프로필에 반영되고, FR-051 미충족 관심사가 '답하는 글이 없는 질문'을 보여 준다."""
    client.post("/api/interest-profiles/run", headers=H["ops"])
    row = next(r for r in client.get("/api/interests", params={"event_id": "E01"}, headers=H["ops"]).json()
               if r["primary_topic"] != "AI 전환 로드맵" and not r["edited_by"])
    pid = row["participant_id"]
    before = client.get(f"/api/interest-profiles/{pid}", headers=H["ops"]).json()
    r = client.patch(f"/api/interests/{pid}/E01", headers=H["ops"], json={"primary_topic": "AI 전환 로드맵", "note": "통화로 확인"})
    assert r.status_code == 200
    after = client.get(f"/api/interest-profiles/{pid}", headers=H["ops"]).json()
    top = after["interests"][0]
    assert (top["topic"], top["role"], top["manually_set"], top["edited_by"]) == ("AI 전환 로드맵", "primary", True, "ops.lee")
    assert top["edit_note"] == "통화로 확인" and len(after["interests"]) >= len(before["interests"])
    assert client.get(f"/api/participants/{pid}").json()["interest_profile"]["interests"][0]["manually_set"] is True
    # 재분석해도 담당자 수정은 유지된다
    client.post("/api/interest-profiles/run", params={"participant_id": pid, "force": True}, headers=H["ops"])
    assert client.get(f"/api/interest-profiles/{pid}", headers=H["ops"]).json()["interests"][0]["manually_set"] is True
    unmet = client.get("/api/interests/unmet", headers=H["ops"]).json()
    assert "답하는 글이 없는 질문" in unmet and "주제별 미충족 질문 수" in unmet
    for q in unmet["답하는 글이 없는 질문"]:
        assert q["question"] and q["participants"] >= 1 and q["topic"]
        assert "@" not in str(q)                                                  # 개인정보 없음


def test_every_human_needed_item_stays_visible(client):
    """담당자 답변이 필요한 항목은 상태값만이 아니라 needs_review 목록에도 사유와 함께 남아 있어야 한다."""
    rows = client.get("/api/interests", headers=H["ops"]).json()
    need = [r for r in rows if r["recommendation"]["answer_status"] == "담당자 답변 필요"]
    assert need and all(r["needs_review"] and any(x.startswith("담당자 답변 필요") for x in r["review_reasons"]) for r in need)
    listed = client.get("/api/interests", params={"needs_review": True}, headers=H["ops"]).json()
    assert {(r["participant_id"], r["event_id"]) for r in need} <= {(r["participant_id"], r["event_id"]) for r in listed}
    # 주제를 고쳐도 질문에 대한 답이 생긴 것은 아니므로 계속 남는다
    one = need[0]
    other = next(t for t in ("AI 전환 로드맵", "AI 도입 우선순위") if t != one["primary_topic"])
    r = client.patch(f"/api/interests/{one['participant_id']}/{one['event_id']}", headers=H["ops"], json={"primary_topic": other}).json()
    if r["recommendation"]["answer_status"] == "담당자 답변 필요":
        assert r["needs_review"] and any(x.startswith("담당자 답변 필요") for x in r["review_reasons"])
    # 누적 프로필: 답변이 필요한 질문이 있으면 검토 대상 + 어느 행사인지 표시
    client.post("/api/interest-profiles/run", params={"force": True}, headers=H["ops"])
    flagged = [p for p in (client.get(f"/api/interest-profiles/{x['participant_id']}", headers=H["ops"]).json()
                           for x in client.get("/api/interest-profiles", params={"needs_review": True}, headers=H["ops"]).json())
               if p["needs_answer_events"]]
    assert flagged and all(p["requires_review"] and any("담당자 답변이 필요한 질문" in m for m in p["review_reasons"]) for p in flagged)


def test_pending_profiles_lists_unanalyzed_people(client):
    """자동 분석이 실패하거나 누락돼도 '분석 필요' 목록에 남는다."""
    from sqlalchemy import text
    import os
    from sqlalchemy import create_engine
    eng = create_engine(os.environ["TEST_DATABASE_URL"])
    with eng.begin() as c:
        pid = c.execute(text("select participant_id from interest_profiles where llm_failed = false limit 1")).scalar()
        c.execute(text("delete from interest_profiles where participant_id = :p"), {"p": pid})
    eng.dispose()
    pending = client.get("/api/interest-profiles/pending", headers=H["ops"]).json()
    assert any(p["participant_id"] == str(pid) and p["reason"] == "no_profile" for p in pending)
    client.post("/api/interest-profiles/run", headers=H["ops"])
    assert not any(p["participant_id"] == str(pid) for p in client.get("/api/interest-profiles/pending", headers=H["ops"]).json())
    assert client.get("/api/interest-profiles/pending", headers=H["sales"]).status_code == 403
