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
os.environ["REAX_AUTO_SEND"] = "0"            # 테스트에서는 스케줄러를 켜지 않고 점검을 직접 호출한다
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
    assert client.get("/api/content/articles").status_code == 401        # 로그인(또는 개발용 헤더) 없이는 접근 불가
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
    assert len(p["links"]) == 1                                                     # FR-061 설문 링크만 (발표 자료는 강사 승인 후 FR-060)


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
    assert hs and hs[0]["priority"] == "1순위"  # C 규칙(lead_rules): 1~5순위, 높은 순 정렬 (FR-134)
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
    detail = client.get(f"/api/participants/{pid}", headers=H["ops"]).json()                       # 회원 조회 API 응답에 관심사·근거 포함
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
    r = client.post("/api/events/E01/roster", headers=H["ops"], files={"file": ("e01.xlsx", buf.getvalue(), "application/octet-stream")})
    assert r.status_code == 200 and r.json()["inserted"] == 2
    attendees = client.get("/api/events/E01/attendees", headers=H["ops"]).json()
    pid = next(a["participant_id"] for a in attendees if a["email"] == "new.applicant01@newco.example")
    detail = client.get(f"/api/participants/{pid}", headers=H["ops"]).json()                       # 백그라운드 작업은 응답 직후 끝난다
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
    assert client.get(f"/api/participants/{pid}", headers=H["ops"]).json()["interest_profile"]["interests"][0]["manually_set"] is True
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


# ======================================================================================================
# 감사 메일 (FR-057~063) — 「메일 정책 v1.0」 §1·§3.1·§6·§8 기준
# ======================================================================================================
def _sql(stmt, **params):
    from sqlalchemy import create_engine, text
    eng = create_engine(TEST_URL)
    with eng.begin() as c:
        res = c.execute(text(stmt), params)
        out = res.fetchall() if res.returns_rows else None
    eng.dispose()
    return out


def _links(client, *event_ids):
    """테스트 DB 에는 E01 만 링크가 있다. 다른 행사도 링크를 채우고 감사 메일 초안을 (다시) 만든다."""
    for e in event_ids:
        _sql("update events set materials_url = :m, survey_url = :s where event_id = :e",
             m=f"https://m.example/{e.lower()}", s=f"https://s.example/{e.lower()}", e=e)
        assert client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": e}).status_code == 200


def _thank(client, event_id):
    return client.get("/api/drafts", params={"kind": "thank_you", "event_id": event_id}, headers=H["ops"]).json()


def test_materials_link_only_after_instructor_approval(client):
    """FR-060·정책 §3.1: 강사가 동의한 경우에만 발표 자료 링크, 동의가 없으면 자료 없이 보낸다. 설문 링크(FR-061)는 항상."""
    assert client.get("/api/thank-you/E01/materials-approval", headers=H["ops"]).json()["approved"] is False
    ds = _thank(client, "E01")
    sample = [d for d in ds if d["status"] != "excluded"]
    assert sample and all("m.example" not in d["body"] and "s.example/e01" in d["body"] for d in sample)
    assert all(any("강사의 공유 승인 전" in r for r in d["reasons"]) for d in sample)             # 이유가 초안에 남는다
    assert client.put("/api/thank-you/E01/materials-approval", headers=H["sales"], json={"approved": True}).status_code == 403
    r = client.put("/api/thank-you/E01/materials-approval", headers=H["ops"], json={"approved": True, "note": "강사 이메일 회신 확인"}).json()
    assert r["approved"] and r["drafts"]                                              # 이미 만든 초안에 반영
    ds = [d for d in _thank(client, "E01") if d["status"] != "excluded"]
    assert all("https://m.example/e01" in d["body"] for d in ds)
    assert all(d["approved_at"] is None for d in ds)                                  # 문안이 바뀌었으니 메일 승인은 다시
    p = client.get(f"/api/drafts/{ds[0]['id']}/preview", headers=H["ops"]).json()
    assert len(p["links"]) == 2                                                       # 자료 + 설문
    client.put("/api/thank-you/E01/materials-approval", headers=H["ops"], json={"approved": False})
    assert all("m.example" not in d["body"] for d in _thank(client, "E01") if d["status"] != "excluded")
    assert client.put("/api/thank-you/E99/materials-approval", headers=H["ops"], json={"approved": True}).status_code == 404


def test_reattendee_sentence_and_one_per_participant(client):
    """정책 §3.1: 재참석자는 같은 문안에 한 문장 추가, 행사마다 1통."""
    ds = [d for d in _thank(client, "E01") if d["status"] != "excluded"]
    assert len({d["participant_id"] for d in ds}) == len(ds)                         # 사람당 한 통
    n = len(ds)
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E01"})
    assert len([d for d in _thank(client, "E01") if d["status"] != "excluded"]) == n  # 다시 만들어도 늘지 않는다
    # E02 에서 처음 만나는 사람이 아니라, E01 에도 왔던 사람은 감사 메일에 한 문장이 더 들어간다
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E05"})
    e5 = [d for d in _thank(client, "E05") if d["status"] != "excluded"]
    again = [d for d in e5 if "이번 행사에도 참석해 주셔서" in d["body"]]
    assert again and len(again) < len(e5)
    assert all("재참석 안내" in d["personalization"] for d in again)


def test_generate_requires_ended_event(client, monkeypatch):
    """FR-057: 행사가 끝난 뒤에만 초안을 만든다."""
    monkeypatch.setenv("REAX_AS_OF", "2026-07-09")                                     # E01 행사 당일 = 아직 종료 전
    r = client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E01"})
    assert r.status_code == 422 and "종료되지 않아" in r.json()["detail"]
    monkeypatch.setenv("REAX_AS_OF", "2026-07-10")
    assert client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E01"}).status_code == 200


def test_schedule_is_next_business_day_9am(client):
    """FR-059·정책 §3.1: 행사 다음 날 09:00, 휴일이면 다음 영업일."""
    ds = [d for d in _thank(client, "E01") if d["status"] != "excluded"]
    assert {d["scheduled_send_at"] for d in ds} == {"2026-07-10T09:00:00+09:00"}
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E06"})   # 9/24(목) → 9/25 추석 → 9/28(월)
    assert {d["scheduled_send_at"] for d in _thank(client, "E06") if d["status"] != "excluded"} == {"2026-09-28T09:00:00+09:00"}


def test_approval_gate_individual_and_virtual_send(client):
    """정책 §1-1·§6: 승인된 것만 나간다. 대표·임원은 한 통씩. 보낸 뒤에는 고치지 않는다. 기한이 지나도 자동 승인 없음."""
    ev = "E01"
    ready = [d for d in _thank(client, ev) if d["status"] == "ready"]
    assert ready
    r = client.post(f"/api/thank-you/{ev}/virtual-send", headers=H["head"]).json()
    assert r["virtual"] is True and r.get("sent", 0) == 0 and r["not_approved"] == len(ready)   # 기한이 지났어도 승인 전엔 안 나간다
    assert client.post(f"/api/thank-you/{ev}/approve", headers=H["ops"]).status_code == 403     # 승인은 본부장
    a = client.post(f"/api/thank-you/{ev}/approve", headers=H["head"]).json()
    assert a["approved"] > 0 and a["needs_individual"] > 0                                      # 대표·임원은 제외
    ind = [d for d in _thank(client, ev) if d["status"] == "ready" and not d["approved_at"]]
    assert {d["id"] for d in ind} == set(a["individual_draft_ids"])
    assert all(any(x.startswith("한 통씩 확인 필요") for x in d["reasons"]) for d in ind)             # 사유가 초안에 남는다
    sent = client.post(f"/api/thank-you/{ev}/virtual-send", headers=H["head"]).json()
    assert sent["sent"] == a["approved"] and sent["not_approved"] == a["needs_individual"]
    one = ind[0]
    assert client.post(f"/api/drafts/{one['id']}/approve", headers=H["ops"]).status_code == 403
    assert client.post(f"/api/drafts/{one['id']}/approve", headers=H["head"]).json()["approved_by"] == "head.kim"
    again = client.post(f"/api/thank-you/{ev}/virtual-send", headers=H["head"]).json()
    assert again["sent"] == 1 and again["already_sent"] == sent["sent"]                         # 한 통은 한 번만
    done = next(d for d in _thank(client, ev) if d["id"] == one["id"])
    assert done["sent_at"] and done["overdue"] is False
    assert client.patch(f"/api/drafts/{done['id']}", headers=H["ops"], json={"body": "x"}).status_code == 422   # 보낸 뒤 수정 불가
    assert client.post(f"/api/drafts/{done['id']}/regenerate", headers=H["ops"]).status_code == 409
    n = len([d for d in _thank(client, ev) if d["status"] != "excluded"])
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": ev})
    assert len([d for d in _thank(client, ev) if d["status"] != "excluded"]) == n
    assert next(d for d in _thank(client, ev) if d["id"] == one["id"])["sent_at"] == done["sent_at"]  # 다시 만들어도 발송 기록 유지


def test_edit_resets_approval(client):
    _links(client, "E06")
    ds = [d for d in _thank(client, "E06") if d["status"] == "ready"]
    d = next(x for x in ds if not any(r.startswith("한 통씩") for r in x["reasons"]))
    client.post(f"/api/drafts/{d['id']}/approve", headers=H["head"])
    assert next(x for x in _thank(client, "E06") if x["id"] == d["id"])["approved_at"]
    client.patch(f"/api/drafts/{d['id']}", headers=H["ops"], json={"body": d["body"].replace("감사합니다.", "감사합니다. 다시 만나 뵙기를 기대합니다.", 1)})
    assert next(x for x in _thank(client, "E06") if x["id"] == d["id"])["approved_at"] is None      # 수정하면 다시 승인


def test_monitor_missing_overdue_and_delay_reasons(client):
    """FR-062 누락 탐지 · FR-063 일정 초과(승인 지연/발송 지연) · 08:30 알림 대상."""
    _links(client, "E02", "E06")
    m = {x["event_id"]: x for x in client.get("/api/thank-you/monitor", headers=H["ops"]).json()}
    e2 = m["E02"]
    assert e2["state"] == "승인 지연" and e2["unapproved"] > 0 and e2["delay"]["승인 지연"] == e2["overdue"]
    assert e2["approval_alert_at"] == "2026-07-24T08:30:00+09:00" and e2["approval_alert_due"] is True
    assert any("승인 지연 (정책 §6)" in i for i in e2["issues"]) and any("강사 승인 전" in i for i in e2["issues"])
    assert all(d["delay_reason"] == "승인 지연" for d in _thank(client, "E02") if d["status"] == "ready")
    # 승인했지만 아직 보내지 않았다 → 발송 지연
    client.post("/api/thank-you/E02/approve", headers=H["head"])
    for d in _thank(client, "E02"):
        if d["status"] == "ready" and not d["approved_at"]:
            client.post(f"/api/drafts/{d['id']}/approve", headers=H["head"])
    assert {x["event_id"]: x for x in client.get("/api/thank-you/monitor", headers=H["ops"]).json()}["E02"]["state"] == "발송 지연"
    client.post("/api/thank-you/E02/virtual-send", headers=H["head"])
    e2 = {x["event_id"]: x for x in client.get("/api/thank-you/monitor", headers=H["ops"]).json()}["E02"]
    assert e2["state"] == "발송 완료" and e2["overdue"] == 0 and e2["sent"] == e2["drafts"]
    # 누락: 초안이 사라지면 탐지한다
    victim = next(d for d in _thank(client, "E06") if d["status"] != "excluded")
    _sql("delete from content_deliveries where draft_id = :i", i=victim["id"])
    _sql("delete from draft_revisions where draft_id = :i", i=victim["id"])
    _sql("delete from approval_logs where draft_id = :i", i=victim["id"])
    _sql("delete from drafts where id = :i", i=victim["id"])
    e6 = {x["event_id"]: x for x in client.get("/api/thank-you/monitor", headers=H["ops"]).json()}["E06"]
    assert e6["state"] == "일부 누락" and e6["missing"] == 1 and victim["participant_id"] in e6["missing_participants"]
    assert any("감사 메일 초안이 없음" in i for i in e6["issues"])
    only = client.get("/api/thank-you/monitor", params={"only_issues": True}, headers=H["ops"]).json()
    assert "E06" in {x["event_id"] for x in only} and all(x["issues"] for x in only)
    client.post("/api/drafts/generate", headers=H["ops"], json={"kind": "thank_you", "event_id": "E06"})   # 다시 만들면 해소
    assert {x["event_id"]: x for x in client.get("/api/thank-you/monitor", headers=H["ops"]).json()}["E06"]["missing"] == 0
    # 설문 링크가 없는 E05 는 승인할 수 없는 초안으로 남는다 (담당자 확인 필요)
    e5 = {x["event_id"]: x for x in client.get("/api/thank-you/monitor", headers=H["ops"]).json()}["E05"]
    assert e5["by_status"].get("blocked") and any("담당자 확인 필요" in i for i in e5["issues"])
    assert client.post("/api/thank-you/E05/approve", headers=H["head"]).json().get("approved", 0) == 0


def test_recheck_before_send_and_contact_check(client):
    """정책 §5 발송 직전 재확인(참석 여부), §2 연락처 확인 필요(이메일 형식)."""
    _links(client, "E03")
    client.post("/api/thank-you/E03/approve", headers=H["head"])
    ds = [d for d in _thank(client, "E03") if d["status"] == "ready" and d["approved_at"]]
    victim = ds[0]
    _sql("update event_participations set attendance_status = 'absent' where participant_id = :p and event_id = 'E03'", p=victim["participant_id"])
    r = client.post("/api/thank-you/E03/virtual-send", headers=H["head"]).json()
    assert r["recheck_failed"] == 1 and r["sent"] == len(ds) - 1
    after = next(d for d in _thank(client, "E03") if d["id"] == victim["id"])
    assert after["sent_at"] is None and after["approved_at"] is None and any("발송 직전 확인" in x for x in after["reasons"])
    # 이메일 형식 오류 → 수정해도 연락처 확인 필요로 남고 승인할 수 없다
    other = next(d for d in _thank(client, "E06") if d["status"] == "ready")
    _sql("update drafts set recipient_email = 'not-an-email' where id = :i", i=other["id"])
    client.patch(f"/api/drafts/{other['id']}", headers=H["ops"], json={"body": other["body"]})
    bad = next(d for d in _thank(client, "E06") if d["id"] == other["id"])
    assert bad["status"] == "blocked" and any("연락처 확인 필요" in x for x in bad["reasons"])
    assert client.post(f"/api/drafts/{other['id']}/approve", headers=H["head"]).status_code == 409


# ======================================================================================================
# 일괄 선택 승인·발송, 예약 자동 발송 (감사 메일) — 메일 정책 §1: 승인된 것만, 자동 승인 없음
# ======================================================================================================
def _fresh(client, event_id):
    """앞선 테스트가 남긴 승인·발송 상태 없이 시작하도록 그 행사의 감사 메일 초안을 지우고 다시 만든다."""
    for stmt in ("delete from content_deliveries where draft_id in (select id from drafts where kind = 'thank_you' and event_id = :e)",
                 "delete from draft_revisions where draft_id in (select id from drafts where kind = 'thank_you' and event_id = :e)",
                 "delete from approval_logs where draft_id in (select id from drafts where kind = 'thank_you' and event_id = :e)",
                 "delete from drafts where kind = 'thank_you' and event_id = :e"):
        _sql(stmt, e=event_id)
    _links(client, event_id)


def _split(drafts):
    normal = [d for d in drafts if d["status"] == "ready" and not any(r.startswith("한 통씩") for r in d["reasons"])]
    indiv = [d for d in drafts if d["status"] == "ready" and any(r.startswith("한 통씩") for r in d["reasons"])]
    return normal, indiv


def test_bulk_select_approve_and_send(client):
    """목록에서 고른 초안만 승인·발송한다. 대표·임원은 일괄에서도 제외, 다른 행사 초안은 무시."""
    _fresh(client, "E04")
    normal, indiv = _split(_thank(client, "E04"))
    assert len(normal) >= 4 and indiv
    other = next(d for d in _thank(client, "E01"))
    pick = [d["id"] for d in normal[:3]]
    r = client.post("/api/thank-you/E04/approve", headers=H["head"], json={"draft_ids": pick + [indiv[0]["id"], other["id"]]}).json()
    assert r["approved"] == 3 and r["needs_individual"] == 1 and r["ignored"] == 1
    assert client.post("/api/thank-you/E04/approve", headers=H["ops"], json={"draft_ids": pick}).status_code == 403
    after = {d["id"]: d for d in _thank(client, "E04")}
    assert all(after[i]["approved_at"] for i in pick)
    assert not after[normal[3]["id"]]["approved_at"] and not after[indiv[0]["id"]]["approved_at"]      # 선택 안 한 것·개별 확인 대상은 그대로
    # 선택 발송: 승인된 2건 + 아직 승인 안 된 1건을 고르면 승인된 것만 나간다
    send = client.post("/api/thank-you/E04/virtual-send", headers=H["head"], json={"draft_ids": pick[:2] + [normal[3]["id"]]}).json()
    assert send["sent"] == 2 and send["not_approved"] == 1
    after = {d["id"]: d for d in _thank(client, "E04")}
    assert after[pick[0]]["sent_at"] and after[pick[1]]["sent_at"] and not after[pick[2]]["sent_at"]     # 선택하지 않은 승인 건은 그대로
    # 본문 없이 호출하면 행사 전체(기존 동작)
    assert client.post("/api/thank-you/E04/virtual-send", headers=H["head"]).json()["sent"] == 1


def test_not_sent_before_scheduled_time(client, monkeypatch):
    """예정 시각(09:00) 전에는 승인됐어도 보내지 않는다."""
    from datetime import datetime
    from app.modules.communications import schedule as S
    _fresh(client, "E03")
    normal, _ = _split(_thank(client, "E03"))
    ids = [d["id"] for d in normal[:2]]
    client.post("/api/thank-you/E03/approve", headers=H["head"], json={"draft_ids": ids})
    at = S.scheduled_send_at(__import__("datetime").date(2026, 8, 13))
    monkeypatch.setattr(S, "now", lambda: at.replace(hour=8, minute=59))
    r = client.post("/api/thank-you/E03/virtual-send", headers=H["head"], json={"draft_ids": ids}).json()
    assert r.get("sent", 0) == 0 and r["not_due"] == 2
    monkeypatch.setattr(S, "now", lambda: at)
    assert client.post("/api/thank-you/E03/virtual-send", headers=H["head"], json={"draft_ids": ids}).json()["sent"] == 2


def test_auto_send_only_approved_and_never_approves(client):
    """예약 자동 발송: 켠 행사에서, 승인된 초안 중 예정 시각이 지난 것만 보낸다. 승인은 하지 않는다."""
    _fresh(client, "E02")
    normal, indiv = _split(_thank(client, "E02"))
    approved_ids = [d["id"] for d in normal[:3]]
    client.post("/api/thank-you/E02/approve", headers=H["head"], json={"draft_ids": approved_ids})
    assert client.put("/api/thank-you/E02/auto-send", headers=H["ops"], json={"enabled": True}).status_code == 403     # 켜는 건 본부장
    assert client.put("/api/thank-you/E99/auto-send", headers=H["head"], json={"enabled": True}).status_code == 404
    # 꺼져 있으면 아무것도 하지 않는다
    assert client.post("/api/thank-you/auto-send/run", headers=H["head"]).json() == []
    assert not any(d["sent_at"] for d in _thank(client, "E02"))
    s = client.put("/api/thank-you/E02/auto-send", headers=H["head"], json={"enabled": True}).json()
    assert s["enabled"] and s["updated_by"] == "head.kim"
    res = client.post("/api/thank-you/auto-send/run", headers=H["head"]).json()
    assert [r["event_id"] for r in res] == ["E02"] and res[0]["sent"] == 3
    after = {d["id"]: d for d in _thank(client, "E02")}
    assert all(after[i]["sent_at"] for i in approved_ids)
    rest = [d for d in after.values() if d["id"] not in approved_ids and d["status"] == "ready"]
    assert rest and not any(d["sent_at"] or d["approved_at"] for d in rest)          # 승인 안 된 건 그대로, 자동 승인 없음
    assert all(d["delay_reason"] == "승인 지연" for d in rest)                         # 승인 지연으로 남는다
    # 다음 점검에서는 새로 보낼 것이 없다 (사람당 한 통)
    again = client.post("/api/thank-you/auto-send/run", headers=H["head"]).json()
    assert again[0].get("sent", 0) == 0 and again[0]["already_sent"] == 3
    mon = {m["event_id"]: m for m in client.get("/api/thank-you/monitor", headers=H["ops"]).json()}["E02"]
    assert mon["auto_send"]["enabled"] and mon["auto_send"]["last_run_at"] and mon["auto_send"]["last_result"]["already_sent"] == 3
    # 다른 행사는 건드리지 않는다
    assert not any(d["sent_at"] for d in _thank(client, "E05"))
    # 승인 후 나중에 승인한 건은 다음 점검에서 나간다
    late = rest[0]["id"]
    client.post(f"/api/drafts/{late}/approve", headers=H["head"])
    assert client.post("/api/thank-you/auto-send/run", headers=H["head"]).json()[0]["sent"] == 1
    # 끄면 더 이상 보내지 않는다
    client.put("/api/thank-you/E02/auto-send", headers=H["head"], json={"enabled": False})
    other = rest[1]["id"]
    client.post(f"/api/drafts/{other}/approve", headers=H["head"])
    assert client.post("/api/thank-you/auto-send/run", headers=H["head"]).json() == []
    assert not next(d for d in _thank(client, "E02") if d["id"] == other)["sent_at"]


def test_manual_edit_applies_even_when_reanalysis_fails(client, monkeypatch):
    """FR-043: LLM 재분석이 실패해 이전 결과를 유지할 때도 담당자의 수정은 프로필에 반영된다 (재분석 필요 표시는 남김)."""
    from app.modules.content import service as content
    client.post("/api/interest-profiles/run", headers=H["ops"])
    rows = [r for r in client.get("/api/interests", params={"event_id": "E01"}, headers=H["ops"]).json()
            if r["primary_topic"] != "교육 효과 측정" and not r["edited_by"]]
    # 질문·설문이 있어 누적 프로필이 만들어진 사람 (근거가 없는 사람은 프로필이 없다)
    pid = next(r["participant_id"] for r in rows
               if client.get(f"/api/interest-profiles/{r['participant_id']}", headers=H["ops"]).status_code == 200)
    real = content.build_profile

    def failing(recs, agent):
        p = real(recs, agent)
        p.llm_failed = True
        return p
    monkeypatch.setattr(content, "build_profile", failing)
    assert client.patch(f"/api/interests/{pid}/E01", headers=H["ops"], json={"primary_topic": "교육 효과 측정", "note": "전화 확인"}).status_code == 200
    p = client.get(f"/api/interest-profiles/{pid}", headers=H["ops"]).json()
    top = p["interests"][0]
    assert (top["topic"], top["role"], top["manually_set"], top["edit_note"]) == ("교육 효과 측정", "primary", True, "전화 확인")
    # 이전 결과를 유지한 경우 '재분석 필요'가 담당자 필요 항목으로 남는다 (이미 실패 상태였던 프로필은 그대로 실패 상태)
    assert p["requires_review"] is True or not any("재분석 필요" in r for r in p["review_reasons"])


def test_merge_with_mail_and_interest_data_moves_everything(client, monkeypatch):
    """동일인 병합(FR-022): 메일 초안·관심사·누적 프로필·영업 인계가 있는 참가자도 병합할 수 있고, 그 기록은 대표 프로필로 옮겨진다."""
    from app.db.orm import session_factory
    from sqlalchemy import text
    monkeypatch.setenv("REAX_LOCAL_MERGE_MANAGER_TOKEN", "merge-test-token")
    client.post("/api/interest-profiles/run", headers=H["ops"])
    with session_factory()() as db:
        row = db.execute(text("""select p.participant_id from participants p
            where p.company_name_normalized is not null
              and exists (select 1 from drafts d where d.participant_id=p.participant_id)
              and exists (select 1 from interest_records i where i.participant_id=p.participant_id)
              and exists (select 1 from interest_profiles f where f.participant_id=p.participant_id)
              and not exists (select 1 from sales_handoffs s where s.participant_id=p.participant_id)
            limit 1""")).first()
        assert row, "초안·관심사·프로필이 모두 있는 참가자가 필요합니다"
        old = row[0]
        cols = [c for c, in db.execute(text("select column_name from information_schema.columns where table_name='participants' and column_name not in ('participant_id')"))]
        new_vals = ", ".join({"email": "'dup-' || email", "normalized_email": "'dup-' || normalized_email",
                              "updated_at": "now() + interval '1 minute'"}.get(c, c) for c in cols)
        new = db.execute(text(f"insert into participants (participant_id, {', '.join(cols)}) "
                              f"select gen_random_uuid(), {new_vals} from participants where participant_id=:p returning participant_id"),
                         {"p": old}).scalar()
        before = {t: db.execute(text(f"select count(*) from {t} where participant_id=:p"), {"p": old}).scalar()
                  for t in ("drafts", "interest_records")}
        db.commit()
    r = client.post("/api/participants/merge", headers={"Authorization": "Bearer merge-test-token"},
                    json={"first_id": str(old), "second_id": str(new)})
    assert r.status_code == 200, r.text
    keeper = r.json()["participant_id"]
    with session_factory()() as db:
        assert db.execute(text("select count(*) from participants where participant_id=:p"), {"p": old}).scalar() == (0 if keeper != str(old) else 1)
        gone = str(old) if keeper != str(old) else str(new)
        for t in ("drafts", "interest_records", "interest_profiles", "content_deliveries"):
            assert db.execute(text(f"select count(*) from {t} where participant_id=:p"), {"p": gone}).scalar() == 0, t
        assert db.execute(text("select count(*) from drafts where participant_id=:p"), {"p": keeper}).scalar() == before["drafts"]
        assert db.execute(text("select count(*) from interest_records where participant_id=:p"), {"p": keeper}).scalar() == before["interest_records"]


def test_analyze_only_when_needed(client):
    """참가자 상세: 분석이 없는 사람만 분석하고, 이미 최신이면 아무것도 하지 않는다."""
    from app.db.orm import session_factory
    from sqlalchemy import text
    client.post("/api/interests/run", headers=H["ops"])
    client.post("/api/interest-profiles/run", headers=H["ops"])
    with session_factory()() as db:
        pid = str(db.execute(text("select participant_id from interest_profiles limit 1")).scalar())
    assert client.post(f"/api/interest-profiles/{pid}/ensure", headers=H["sales"]).status_code == 403
    assert client.post(f"/api/interest-profiles/{pid}/ensure", headers=H["ops"]).json() == {"analyzed": 0}
    with session_factory()() as db:                                  # 새 참가자처럼 결과가 없는 상태
        db.execute(text("delete from interest_edits where record_id in (select id from interest_records where participant_id=:p)"), {"p": pid})
        db.execute(text("delete from interest_records where participant_id=:p"), {"p": pid})
        db.execute(text("delete from interest_profiles where participant_id=:p"), {"p": pid})
        db.commit()
    assert client.post(f"/api/interest-profiles/{pid}/ensure", headers=H["ops"]).json() == {"analyzed": 1}
    assert client.get(f"/api/interest-profiles/{pid}", headers=H["ops"]).status_code == 200
    assert client.post(f"/api/interest-profiles/{pid}/ensure", headers=H["ops"]).json() == {"analyzed": 0}


def test_rules_only_results_are_reanalyzed_when_ai_is_on(client, monkeypatch):
    """AI 없이 분석돼 남은 결과는 AI 가 켜지면 다시 분석 대상이 되고, 꺼져 있으면 다시 시도하지 않는다."""
    from types import SimpleNamespace

    from app.db.orm import session_factory
    from app.modules.content import service as content
    from app.modules.content.models import InterestRecord
    from app.modules.participants.b_view import ParticipantView
    from sqlalchemy import select
    client.post("/api/interests/run", headers=H["ops"])
    client.post("/api/interest-profiles/run", headers=H["ops"])
    with session_factory()() as db:
        rec = db.scalar(select(InterestRecord).where(InterestRecord.edited_by.is_(None)).limit(1))
        pid = str(rec.participant_id)
        rec.review_reasons = ["사전 질문 분류 신뢰도 낮음 → 담당자 확인 (LLM 미사용)"]
        db.commit()
        src = ParticipantView(db.connection())
        monkeypatch.setattr(content, "LLMClient", lambda *a, **k: SimpleNamespace(available=False))
        assert pid not in content.needing_analysis(db, src, {pid})
        monkeypatch.setattr(content, "LLMClient", lambda *a, **k: SimpleNamespace(available=True, provider="openai", model="m"))
        assert pid in content.needing_analysis(db, src, {pid})
        assert content.ai_status(db)["rules_only_waiting"] >= 1
    assert client.get("/api/ai/status", headers=H["sales"]).status_code == 403
    assert "enabled" in client.get("/api/ai/status", headers=H["ops"]).json()


def test_saved_ai_answers_give_same_result_without_key(client, monkeypatch, tmp_path):
    """저장소에 둔 AI 답을 불러오면 키 없이도 AI 판단 결과가 나오고, 같은 답을 두 번 넣지 않는다."""
    import json as _json

    from sqlalchemy import delete, select

    from app.db.orm import session_factory
    from app.modules.content import service as content
    from app.modules.content.models import InterestRecord, LLMAnalysisCache
    from app.modules.participants.b_view import ParticipantView

    class FakeAI:
        model, available, calls = "gpt-4.1-mini", True, 0

        def call_tool(self, *a, **k):
            FakeAI.calls += 1
            return {"topics": [{"topic": "개발자 채용 평가", "confidence": 0.9}], "needs_human_answer": True, "reason": "시험"}

    class NoKey(FakeAI):
        model, available = "", False

        def call_tool(self, *a, **k):
            raise AssertionError("키가 없으면 AI 를 부르지 않는다")

    def snapshot(db):
        return {(str(r.participant_id), r.event_id): (r.primary_topic, r.engine) for r in db.scalars(select(InterestRecord))}

    with session_factory()() as db:
        src = ParticipantView(db.connection())
        db.execute(delete(LLMAnalysisCache))
        monkeypatch.setattr(content, "LLMClient", lambda *a, **k: FakeAI())
        content.run_interests(db, src)
        with_ai = snapshot(db)
        assert any(v[1] == "rules+llm" for v in with_ai.values())
        saved = {r.key: r.result for r in db.scalars(select(LLMAnalysisCache))}
        path = tmp_path / "llm_cache.json"
        path.write_text(_json.dumps({"model": "gpt-4.1-mini", "entries": saved}, ensure_ascii=False), encoding="utf-8")
        db.execute(delete(LLMAnalysisCache))
        db.commit()
        monkeypatch.setenv("REAX_LLM_REPLAY", "1")
        assert content.load_llm_cache(db, path) == len(saved)
        assert content.load_llm_cache(db, path) == 0
        db.commit()
        monkeypatch.setattr(content, "LLMClient", lambda *a, **k: NoKey())
        content.run_interests(db, src)
        assert snapshot(db) == with_ai
