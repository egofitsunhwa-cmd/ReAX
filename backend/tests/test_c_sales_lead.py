"""C(한지원) 영업 인계 규칙·후보·맡기 테스트 (FR-126~138, 2026-12-02 결정).

규칙 판정은 DB 없이, 후보·맡기 API는 테스트 전용 PostgreSQL 로 확인한다.
  export TEST_DATABASE_URL=postgresql+psycopg://USER:PW@127.0.0.1:5432/reax_test
  python -m pytest backend/tests/test_c_sales_lead.py -q
"""

import os
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]
os.environ["REAX_DISABLE_LLM"] = "1"
TEST_URL = os.environ.get("TEST_DATABASE_URL")
H = {r: {"X-Role": r, "X-User": u} for r, u in (("head", "head.kim"), ("ops", "ops.lee"), ("sales", "sales.park"))}

EV = date(2026, 11, 2)          # 월요일, 휴일 아님


def _eval(**kw):
    from app.rules import lead_rules
    base = dict(event_date=EV, job_title="과장", has_question=False, adoption={}, survey=None,
                previous_events=[], contacts=[])
    return lead_rules.evaluate(**{**base, **kw})


# ---------------------------------------------------------------- 규칙 판정 (DB 없음)
def test_direct_request_is_handed_first():
    d = _eval(contacts=[{"source": "현장 메모", "memo": "견적서를 보내 달라고 함"}])
    assert (d.is_lead, d.stage, d.rank, d.priority) == (True, "handed", 1, "1순위")
    assert d.lead_types == ["직접 요청"] and "FR-127" in d.reasons[0]


def test_contact_wish_is_handed_with_due_two_business_days():
    d = _eval(survey={"contact_requested": True})
    assert (d.stage, d.rank) == ("handed", 2)
    assert d.due_date == date(2026, 11, 4)          # 행사 + 영업일 2일 (FR-143 놓친 고객 기준)


def test_due_skips_holidays():
    d = _eval(event_date=date(2026, 10, 2), survey={"contact_requested": True})   # 금 → 10/5(휴)·10/6·10/7
    assert d.due_date == date(2026, 10, 7)


def test_exec_attending_twice_is_handed_rank4():                                # FR-133
    d = _eval(job_title="상무", previous_events=["세미나 A"])
    assert (d.is_lead, d.stage, d.rank) == (True, "handed", 4)
    assert d.lead_types == ["결정권자 재참석"] and "실제 참석 2회" in d.reasons[0]


def test_exec_first_visit_and_repeat_non_exec_are_candidates_rank5():          # 요구사항 밖 추가
    first = _eval(job_title="CEO")
    again = _eval(job_title="팀장", previous_events=["세미나 A", "웨비나 D"])
    assert (first.is_lead, first.stage, first.rank, first.lead_types) == (False, "candidate", 5, ["임원 첫 참석"])
    assert (again.stage, again.rank, again.lead_types) == ("candidate", 5, ["재참석"])
    assert "실제 참석 3회" in again.reasons[0]


def test_adoption_intent_is_candidate_rank3():
    d = _eval(survey={"adoption_intent": "considering"})
    assert (d.is_lead, d.stage, d.rank) == (False, "candidate", 3)
    assert d.due_date is None


def test_specific_question_uses_b_signal():                                     # FR-130 판정은 B 신호
    d = _eval(has_question=True, adoption={"level": "planning", "reasons": ["사전 질문: 비용이 얼마인가요"]})
    assert (d.stage, d.rank, d.lead_types) == ("candidate", 5, ["구체적 질문"])


def test_several_conditions_take_highest_rank_and_keep_all_reasons():           # FR-134·135
    d = _eval(job_title="전무", previous_events=["세미나 A"], survey={"adoption_intent": "yes"})
    assert (d.stage, d.rank) == ("handed", 3)                     # 바로 인계(4) + 도입 의향(3) → 3순위
    assert d.lead_types == ["도입 의향", "결정권자 재참석"] and len(d.reasons) == 2


def test_no_condition_is_not_a_lead():
    d = _eval()
    assert (d.is_lead, d.stage, d.lead_types) == (False, None, [])


def test_rank_of_orders_old_values_last():
    from app.rules import lead_rules
    assert lead_rules.rank_of("3순위") == 3
    assert lead_rules.rank_of("high") > lead_rules.rank_of("5순위")


# ---------------------------------------------------------------- 후보·맡기 API (DB)
@pytest.fixture(scope="module")
def client():
    if not TEST_URL:
        pytest.skip("TEST_DATABASE_URL(테스트 전용 PostgreSQL DB)이 필요합니다")
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    assert "test" in (make_url(TEST_URL).database or "")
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
    from app.main import app
    from app.modules.content import service as content
    from app.modules.participants.b_view import ParticipantView
    from app.modules.sales import service as sales
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    S = sessionmaker(bind=eng, expire_on_commit=False)
    with S() as db:
        src = ParticipantView(db.connection())
        content.seed_articles(db)
        content.run_interests(db, src, "E01")
        sales.build_handoffs(db, src, "E01")

    def override():
        with S() as db:
            yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    eng.dispose()


def test_handoffs_are_only_handed_and_sorted_by_rank(client):
    from app.rules import lead_rules
    hs = client.get("/api/sales/handoffs", headers=H["ops"]).json()
    assert hs
    ranks = [lead_rules.rank_of(h["priority"]) for h in hs]
    assert ranks == sorted(ranks)
    assert all(set(h["lead_types"]) & lead_rules.HANDED for h in hs)       # 후보만 걸린 사람은 인계 목록에 없음


def test_overdue_days_count_only_waiting_handoffs(client):
    from datetime import date
    from app.core.config import as_of
    for h in client.get("/api/sales/handoffs", headers=H["ops"]).json():
        if h["overdue"]:
            assert h["overdue_days"] == (as_of() - date.fromisoformat(h["due_date"])).days > 0
        else:
            assert h["overdue_days"] == 0       # 화면에 'N일 초과' 로 보여 줌 (화면 점검 12-03)


def test_candidates_exclude_handed_and_are_sorted(client):
    hs = {(h["participant_id"], h["event_id"]) for h in client.get("/api/sales/handoffs", headers=H["ops"]).json()}
    cs = client.get("/api/sales/candidates", params={"event_id": "E01"}, headers=H["sales"]).json()
    assert cs, "가상데이터 E01 에 영업 후보가 있어야 합니다"
    assert not {(c["participant_id"], c["event_id"]) for c in cs} & hs
    assert [c["rank"] for c in cs] == sorted(c["rank"] for c in cs)
    assert all(c["basis"] for c in cs)


def test_sales_takes_candidate_once(client):
    c = client.get("/api/sales/candidates", params={"event_id": "E01"}, headers=H["sales"]).json()[0]
    body = {"participant_id": c["participant_id"], "event_id": c["event_id"]}
    assert client.post("/api/sales/candidates/take", headers=H["ops"], json=body).status_code == 403
    r = client.post("/api/sales/candidates/take", headers=H["sales"], json=body)
    assert r.status_code == 201, r.text
    h = r.json()
    assert h["status"] == "인계 대기" and h["basis"][0].startswith("영업팀이 맡음")
    assert h["priority"] == c["priority"] and h["due_date"]
    left = client.get("/api/sales/candidates", params={"event_id": "E01"}, headers=H["sales"]).json()
    assert body not in [{"participant_id": x["participant_id"], "event_id": x["event_id"]} for x in left]
    assert client.post("/api/sales/candidates/take", headers=H["sales"], json=body).status_code == 409


# ---------------------------------------------------------------- 매니저 판단으로 넘기기 (요구사항 밖 추가)
def test_manager_hands_over_with_reason(client):
    from app.rules import lead_rules
    c = client.get("/api/sales/candidates", params={"event_id": "E01"}, headers=H["ops"]).json()[0]
    body = {"participant_id": c["participant_id"], "event_id": c["event_id"], "reason": "현장에서 도입 일정 질문"}
    assert client.post("/api/sales/handoffs/manual", headers=H["sales"], json=body).status_code == 403
    assert client.post("/api/sales/handoffs/manual", headers=H["ops"], json={**body, "reason": " "}).status_code == 422
    r = client.post("/api/sales/handoffs/manual", headers=H["ops"], json=body)
    assert r.status_code == 201, r.text
    h = r.json()
    assert h["status"] == "영업팀 요청" and h["lead_types"][0] == "매니저 판단"
    assert h["basis"][0] == "매니저 판단 (ops.lee): 현장에서 도입 일정 질문"
    assert lead_rules.rank_of(h["priority"]) == c["rank"]                 # 후보 순위를 그대로 씀
    assert client.post("/api/sales/handoffs/manual", headers=H["head"], json=body).status_code == 409


def test_manager_can_hand_over_person_without_conditions(client):
    from app.db.schema import event_participations
    from sqlalchemy import create_engine, select
    eng = create_engine(TEST_URL)
    with eng.connect() as conn:
        pids = [str(r.participant_id) for r in conn.execute(select(event_participations.c.participant_id)
                                                             .where(event_participations.c.event_id == "E01"))]
    eng.dispose()
    taken = {h["participant_id"] for h in client.get("/api/sales/handoffs", headers=H["ops"]).json()}
    taken |= {c["participant_id"] for c in client.get("/api/sales/candidates", params={"event_id": "E01"}, headers=H["ops"]).json()}
    plain = next(p for p in pids if p not in taken)
    r = client.post("/api/sales/handoffs/manual", headers=H["head"],
                    json={"participant_id": plain, "event_id": "E01", "reason": "본부장 판단"})
    h = r.json()                                   # 불참자도 넘길 수 있다 (조건 판정은 참고로만 붙음)
    assert r.status_code == 201 and h["lead_types"][0] == "매니저 판단" and h["status"] == "영업팀 요청"
    assert h["priority"] == "5순위" if len(h["lead_types"]) == 1 else h["priority"].endswith("순위")


# ---------------------------------------------------------------- 영업 상태 규칙 (FR-141·214)
def _handoffs(client):
    return client.get("/api/sales/handoffs", headers=H["ops"]).json()


def _patch(client, hid, role, **body):
    return client.patch(f"/api/sales/handoffs/{hid}/status", headers=H[role], json=body)


def test_only_sales_changes_status_and_history_is_kept(client):
    h = _handoffs(client)[0]
    assert _patch(client, h["id"], "ops", status="연락 완료").status_code == 403            # 매니저는 '영업팀 요청'만
    assert _patch(client, h["id"], "ops", status="영업팀 요청", note="연락 늦음").status_code == 200
    assert _patch(client, h["id"], "sales", status="연락 완료", note="전화함").status_code == 200
    hist = client.get(f"/api/sales/handoffs/{h['id']}/status-history", headers=H["head"]).json()
    assert [(x["from"], x["to"], x["changed_by"]) for x in hist][-2:] == [
        (h["status"], "영업팀 요청", "ops.lee"), ("영업팀 요청", "연락 완료", "sales.park")]


def test_close_needs_reason_and_hold_needs_date(client):
    h = _handoffs(client)[1]
    assert _patch(client, h["id"], "sales", status="종료").status_code == 422
    assert _patch(client, h["id"], "sales", status="보류").status_code == 422
    assert _patch(client, h["id"], "sales", status="보류", follow_up_date="2026-09-01").status_code == 422  # 지난 날
    assert _patch(client, h["id"], "sales", status="보류", note="예산 확정 뒤", follow_up_date="2026-10-01").status_code == 200
    due = client.get("/api/sales/follow-ups", headers=H["sales"]).json()                     # 기준일 2026-10-01
    assert [x["id"] for x in due] == [h["id"]] and due[0]["follow_up_date"] == "2026-10-01"
    assert _patch(client, h["id"], "sales", status="종료", note="올해 도입 계획 없음").status_code == 200
    assert client.get("/api/sales/follow-ups", headers=H["sales"]).json() == []


def test_quote_then_meeting_counts_one_inquiry(client):
    from app.modules.sales.c_models import SalesInquiry
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    h = _handoffs(client)[2]
    url = f"/api/sales/handoffs/{h['id']}/results"
    assert client.post(url, headers=H["sales"], json={"outcome": "견적 요청", "contacted_at": "2026-10-02"}).status_code == 201
    assert _patch(client, h["id"], "sales", status="미팅 확정").status_code == 200
    eng = create_engine(TEST_URL)
    with Session(eng) as db:
        rows = list(db.scalars(select(SalesInquiry).where(SalesInquiry.participant_id == h["participant_id"])))
    eng.dispose()
    assert len(rows) == 1 and (rows[0].inquiry_type, rows[0].inquiry_date.isoformat()) == ("견적 요청", "2026-10-02")


# ---------------------------------------------------------------- 문의 실적 (FR-145~147)
def test_attribution_is_latest_attended_event_on_or_before_inquiry():
    from app.modules.reporting.inquiries import attribute
    attended = [("E01", date(2026, 9, 10)), ("E03", date(2026, 10, 15)), ("E02", date(2026, 9, 30))]
    assert attribute(attended, date(2026, 10, 2)) == "E02"          # 문의일 이후 E03 은 제외
    assert attribute(attended, date(2026, 9, 30)) == "E02"          # 당일 포함
    assert attribute(attended, date(2026, 9, 1)) is None            # 그 전에 참석한 행사가 없음
    assert attribute([], date(2026, 10, 2)) is None                 # 불참 행사는 애초에 목록에 없음


def test_inquiry_report_by_role(client):
    full = client.get("/api/reports/inquiries", headers=H["head"]).json()
    assert full["total"] >= 1 and full["total"] == sum(e["inquiries"] for e in full["by_event"])
    assert {"participant_id", "name", "company"} <= set(full["items"][0])
    assert all(i["inquiry_type"] in ("견적 요청", "미팅 확정") for i in full["items"])     # FR-146
    assert full["by_event"][0]["event_id"] == "E01"                                       # E01 참석 뒤 문의
    num = client.get("/api/reports/inquiries", headers=H["sales"]).json()
    assert num["total"] == full["total"] and "name" not in num["items"][0]               # 영업팀은 숫자만


# ---------------------------------------------------------------- 역할별 이력 (FR-144) · 자동 인계 (FR-136) · 연락처 (FR-128)
def test_event_team_sees_result_summary_only(client):
    h = _handoffs(client)[3]
    url = f"/api/sales/handoffs/{h['id']}/results"
    body = {"outcome": "연락 완료", "contacted_at": "2026-10-01", "memo": "예산 3천만 원 언급",
            "promise_text": "사례집 보내기", "promise_owner": "sales.park", "promise_due": "2026-10-08"}
    assert client.post(url, headers=H["sales"], json=body).status_code == 201
    mine = client.get(url, headers=H["sales"]).json()[-1]
    theirs = client.get(url, headers=H["ops"]).json()[-1]
    assert mine["memo"] == "예산 3천만 원 언급" and mine["promise_text"] == "사례집 보내기"
    assert set(theirs) == {"id", "outcome", "status_after", "contacted_at", "recorded_by", "recorded_at"}
    listed = {x["id"]: x for x in _handoffs(client)}[h["id"]]
    assert listed["status"] == "연락 완료" and listed["status_changed_at"]            # 상태·마지막으로 바꾼 날


def test_auto_handoff_runs_build_and_never_raises(client, monkeypatch):
    from app.modules.sales import leads
    from sqlalchemy import create_engine
    eng = create_engine(TEST_URL)
    before = len(_handoffs(client))
    leads.auto_handoff(eng, "E01")                                       # 이미 넘어간 건은 그대로, 늘거나 줄지 않음
    assert len(_handoffs(client)) == before
    monkeypatch.setattr(leads, "build_handoffs", lambda *a, **k: 1 / 0)
    leads.auto_handoff(eng, "E01")                                       # 실패해도 예외를 밖으로 내지 않음
    monkeypatch.setenv("REAX_AUTO_HANDOFF", "0")
    called = []
    monkeypatch.setattr(leads, "build_handoffs", lambda *a, **k: called.append(1))
    leads.auto_handoff(eng, "E01")
    assert called == []
    eng.dispose()


def test_upload_endpoints_schedule_auto_handoff():
    import inspect
    from app import main
    src = inspect.getsource(main)
    assert src.count("background.add_task(auto_handoff") == 3            # 명단·설문·현장 메모


def test_contact_wish_without_email_is_not_handed(client):
    """FR-128 이메일 없는 연락 희망 응답은 참가자와 연결되지 않아 '연락처 확인 필요'(A)에 남고, 인계되지 않는다."""
    from app.db.schema import survey_responses
    from sqlalchemy import create_engine, select
    eng = create_engine(TEST_URL)
    with eng.connect() as conn:
        orphan = conn.execute(select(survey_responses.c.response_id).where(
            survey_responses.c.contact_requested.is_(True), survey_responses.c.participant_id.is_(None))).all()
    eng.dispose()
    queue = client.get("/api/surveys/contact-check", headers=H["ops"]).json()
    assert len(queue) == len([o for o in orphan])
    handed = {h["participant_id"] for h in _handoffs(client)}
    assert None not in handed


# ---------------------------------------------------------------- 다시 판정해도 사람이 넘긴 표시 유지 · 인계 누락 (FR-143)
def test_rebuild_keeps_manual_handover_marks(client):
    from app.modules.sales import leads
    from sqlalchemy import create_engine
    manual = [h for h in _handoffs(client) if h["lead_types"][0] == "매니저 판단"]
    taken = [h for h in _handoffs(client) if (h["basis"] or [""])[0].startswith("영업팀이 맡음")]
    assert manual and taken
    eng = create_engine(TEST_URL)
    leads.auto_handoff(eng, "E01")
    eng.dispose()
    after = {h["id"]: h for h in _handoffs(client)}
    for h in manual:
        assert after[h["id"]]["lead_types"][0] == "매니저 판단" and after[h["id"]]["basis"][0] == h["basis"][0]
        assert after[h["id"]]["due_date"] == h["due_date"]
    for h in taken:
        assert after[h["id"]]["basis"][0] == h["basis"][0]


def test_missing_handoffs_is_empty_after_auto_handoff(client):
    assert client.get("/api/sales/missing", headers=H["sales"]).status_code == 403
    assert client.get("/api/sales/missing", params={"event_id": "E01"}, headers=H["ops"]).json() == []


def test_keep_handover_unit():
    from types import SimpleNamespace
    from app.rules import lead_rules
    h = SimpleNamespace(lead_types=["매니저 판단", "재참석"], priority="5순위", due_date=date(2026, 10, 2),
                        packet={"인계 근거": ["매니저 판단 (ops.lee): 예산 질문", "실제 참석 2회"]})
    dec = _eval(survey={"contact_requested": True})                       # 나중에 설문 연락 희망이 들어옴
    lead_rules.keep_handover(h, dec)
    assert dec.lead_types == ["매니저 판단", "연락 희망"] and dec.priority == "2순위"
    assert dec.reasons[0] == "매니저 판단 (ops.lee): 예산 질문" and dec.due_date == date(2026, 10, 2)


def test_exec_titles_follow_contact_criteria():                                 # FR-105 연락 기준 값
    d = _eval(job_title="이사", previous_events=["세미나 A"], exec_titles={"이사"})
    assert (d.stage, d.rank) == ("handed", 4)
    assert _eval(job_title="상무", previous_events=["세미나 A"], exec_titles={"이사"}).stage == "candidate"


def test_exec_titles_without_consent_module_use_rule_file(monkeypatch):
    import builtins
    from app.rules import lead_rules
    real = builtins.__import__

    def no_consent(name, *a, **kw):
        if name.startswith("app.modules.consent"):
            raise ImportError(name)
        return real(name, *a, **kw)
    monkeypatch.setattr(builtins, "__import__", no_consent)
    assert lead_rules.exec_titles(object()) == lead_rules.EXEC_TITLES
    assert lead_rules.exec_titles(None) == lead_rules.EXEC_TITLES
    assert lead_rules.handed_due_days(object()) == lead_rules.handed_due_days(None) == 2


def test_handed_due_days_follow_contact_criteria():                             # FR-137 연락 기준 값 (영업일)
    assert _eval(survey={"contact_requested": True}, due_days=3).due_date == date(2026, 11, 5)
    assert _eval(survey={"contact_requested": True}).due_date == date(2026, 11, 4)


def test_today_is_the_demo_reference_date(client):
    """결과 입력 '연락한 날' 기본값 — 브라우저 날짜가 아니라 서버 기준일 (화면 점검 12-03)"""
    assert client.get("/api/sales/today", headers=H["sales"]).json() == {"as_of": "2026-10-01"}


def _alert(client, role, key):
    items = client.get("/api/notifications", headers=H[role]).json()["items"]
    return next((i["count"] for i in items if i["key"] == key), 0)


def test_sales_area_alerts_count_open_work_and_drop_when_done(client):
    """상단바 알림 — 매니저: 영업팀이 아직 안 받은 요청 / 영업팀장: 다시 연락할 날이 된 고객. 처리하면 준다."""
    h = [x for x in _handoffs(client) if x["status"] == "인계 대기"][-1]
    req0, due0 = _alert(client, "ops", "sales_request_waiting"), _alert(client, "sales", "follow_up_due")
    assert _patch(client, h["id"], "ops", status="영업팀 요청", note="연락 늦음").status_code == 200
    assert _alert(client, "ops", "sales_request_waiting") == req0 + 1
    assert _patch(client, h["id"], "sales", status="보류", note="예산 확정 뒤", follow_up_date="2026-10-01").status_code == 200
    assert _alert(client, "ops", "sales_request_waiting") == req0                       # 영업팀이 받으면 준다
    assert _alert(client, "sales", "follow_up_due") == due0 + 1                          # 기준일 2026-10-01
    labels = {i["key"]: i["label"] for i in client.get("/api/notifications", headers=H["sales"]).json()["items"]}
    assert labels["follow_up_due"] == "다시 연락 필요"                                   # 지원 님 결정 (12-03)
    labels = {i["key"]: i["label"] for i in client.get("/api/notifications", headers=H["ops"]).json()["items"]}
    assert labels.get("sales_request_waiting", "영업팀 요청") == "영업팀 요청"
    assert _patch(client, h["id"], "sales", status="연락 완료", note="통화함").status_code == 200
    assert _alert(client, "sales", "follow_up_due") == due0
    keys = {i["key"] for i in client.get("/api/notifications", headers=H["head"]).json()["items"]}
    assert not keys & {"sales_request_waiting", "follow_up_due"}
def test_funnel_counts_handed_responded_entered(client):                       # 대시보드 '영업 리드' 퍼널 (12-03)
    hs = client.get("/api/sales/handoffs", headers=H["ops"]).json()
    f = client.get("/api/sales/funnel", headers=H["head"]).json()
    assert f["handed"] == len(hs)
    assert f["handed"] >= f["responded"] >= f["entered"]
    waiting = sum(h["status"] in ("인계 대기", "영업팀 요청") for h in hs)
    assert f["responded"] >= len(hs) - waiting
    entered = sum(bool(client.get(f"/api/sales/handoffs/{h['id']}/results", headers=H["sales"]).json()) for h in hs)
    assert f["entered"] == entered and entered >= 1                              # 앞 테스트에서 결과를 입력함

    h = next(h for h in hs if h["status"] == "인계 대기")                       # 영업팀이 상태만 바꿔도 '대응'
    before = f["responded"]
    client.patch(f"/api/sales/handoffs/{h['id']}/status", headers=H["sales"], json={"status": "연락 완료"})
    after = client.get("/api/sales/funnel", headers=H["sales"]).json()
    assert after["responded"] == before + 1 and after["entered"] == f["entered"]


def test_finish_alerts_request_to_sales_and_result_to_manager(client):        # 12-03 마무리 ①②
    h = [x for x in _handoffs(client) if x["status"] == "인계 대기"][0]
    req0, new0 = _alert(client, "sales", "sales_requested"), _alert(client, "ops", "sales_result_new")
    assert _patch(client, h["id"], "ops", status="영업팀 요청", note="빨리 연락").status_code == 200
    assert _alert(client, "sales", "sales_requested") == req0 + 1                      # 영업팀장에게 '영업팀 요청'
    items = {i["key"]: i for i in client.get("/api/notifications", headers=H["sales"]).json()["items"]}
    assert items["sales_requested"]["label"] == "영업팀 요청" and "view=" in items["sales_requested"]["href"]
    body = {"outcome": "연락 완료", "contacted_at": "2026-10-01", "method": "전화"}
    assert client.post(f"/api/sales/handoffs/{h['id']}/results", headers=H["sales"], json=body).status_code == 201
    assert _alert(client, "sales", "sales_requested") == req0                          # 결과를 넣으면 요청에서 빠짐
    assert _alert(client, "ops", "sales_result_new") == new0 + 1                       # 매니저에게 '영업 결과 도착'
    listed = next(x for x in _handoffs(client) if x["id"] == h["id"])
    assert listed["result_new"] is True


def test_finish_basis_without_fr_numbers_and_names_instead_of_ids(client):    # 12-03 마무리 ③④
    from sqlalchemy import create_engine, text
    eng = create_engine(TEST_URL)
    with eng.begin() as c:
        c.execute(text("INSERT INTO user_accounts (login_id, display_name, role, password_hash, active, created_at) "
                       "VALUES ('sales.park', '박영업', 'sales', 'x', true, now()), ('ops.lee', '이운영', 'ops', 'x', true, now()) "
                       "ON CONFLICT (login_id) DO NOTHING"))
    eng.dispose()
    hs = _handoffs(client)
    assert all("FR-" not in b and "()" not in b and "요구사항" not in b for h in hs for b in (h["basis"] or []))
    cs = client.get("/api/sales/candidates", headers=H["sales"]).json()
    assert all("FR-" not in b for c in cs for b in c["basis"])
    h = next(x for x in hs if x.get("result_new"))
    d = client.get(f"/api/sales/handoffs/{h['id']}", headers=H["ops"]).json()
    assert all("FR-" not in b for b in d["packet"].get("인계 근거", []))
    hist = client.get(f"/api/sales/handoffs/{h['id']}/status-history", headers=H["ops"]).json()
    assert {c["changed_by"] for c in hist} <= {"박영업", "이운영"}
    res = client.get(f"/api/sales/handoffs/{h['id']}/results", headers=H["ops"]).json()
    assert {r["recorded_by"] for r in res} == {"박영업"}


def test_manager_request_does_not_overwrite_sales_progress(client):            # 플로우 점검 12-03 (매니저 30~32)
    h = [x for x in _handoffs(client) if x["status"] == "인계 대기"][0]
    assert _patch(client, h["id"], "sales", status="미팅 확정", note="다음 주 미팅").status_code == 200
    r = _patch(client, h["id"], "ops", status="영업팀 요청", note="확인 부탁")
    assert r.status_code == 422 and "인계 대기" in r.json()["detail"]
    after = next(x for x in _handoffs(client) if x["id"] == h["id"])
    assert after["status"] == "미팅 확정"                                           # 영업팀이 기록한 상태가 그대로
    hist = client.get(f"/api/sales/handoffs/{h['id']}/status-history", headers=H["ops"]).json()
    assert hist[-1]["to"] == "미팅 확정"                                            # 이력에도 남지 않음
    c = client.get("/api/sales/candidates", headers=H["sales"]).json()[0]          # 새 인계 대기 건 (영업팀이 맡기)
    w = client.post("/api/sales/candidates/take", headers=H["sales"],
                    json={"participant_id": c["participant_id"], "event_id": c["event_id"]}).json()
    assert w["status"] == "인계 대기"                                                # 인계 대기 건에는 그대로 보낼 수 있다
    assert _patch(client, w["id"], "head", status="영업팀 요청", note="빨리").status_code == 200
    assert _patch(client, w["id"], "ops", status="영업팀 요청", note="한 번 더").status_code == 422   # 이미 요청한 건


# ---------------------------------------------------------------- 플로우 점검 12-03 (영업팀장)
def _waiting(client):
    w = [x for x in _handoffs(client) if x["status"] == "인계 대기"]
    if w:
        return w[0]
    c = client.get("/api/sales/candidates", headers=H["sales"]).json()[0]
    return client.post("/api/sales/candidates/take", headers=H["sales"],
                       json={"participant_id": c["participant_id"], "event_id": c["event_id"]}).json()


def _result(client, hid, outcome, **kw):
    return client.post(f"/api/sales/handoffs/{hid}/results", headers=H["sales"],
                       json={"outcome": outcome, "contacted_at": "2026-10-01", "method": "전화", **kw})


def test_no_reply_is_not_done_and_comes_back_on_follow_up_date(client):         # 06 · 08
    h = _waiting(client)
    assert _result(client, h["id"], "회신 없음").status_code == 422                 # 다시 연락할 날 필수
    assert _result(client, h["id"], "회신 없음", follow_up_date="2026-09-30").status_code == 422  # 지난 날
    r = _result(client, h["id"], "회신 없음", follow_up_date="2026-10-06")
    assert r.status_code == 201 and r.json()["status_after"] == "연락 완료"
    row = next(x for x in _handoffs(client) if x["id"] == h["id"])
    assert row["next_contact"] == "2026-10-06"                                       # 목록 기한 칸
    fu = {x["id"]: x for x in client.get("/api/sales/follow-ups", headers=H["sales"]).json()}
    assert fu[h["id"]]["follow_up_date"] == "2026-10-06" and fu[h["id"]]["due"] is False   # 예정
    due0 = _alert(client, "sales", "follow_up_due")
    assert _result(client, h["id"], "견적 요청", follow_up_date="2026-10-01").status_code == 201  # 다음 할 일 날짜
    fu = {x["id"]: x for x in client.get("/api/sales/follow-ups", headers=H["sales"]).json()}
    assert fu[h["id"]]["due"] is True and _alert(client, "sales", "follow_up_due") == due0 + 1   # 오늘까지
    assert _result(client, h["id"], "미팅 확정").status_code == 201                  # 날짜 없이 남기면 빠짐
    assert h["id"] not in {x["id"] for x in client.get("/api/sales/follow-ups", headers=H["sales"]).json()}
    assert _result(client, h["id"], "진행 안 함", memo="예산 없음", follow_up_date="2026-10-09").status_code == 201
    row = next(x for x in _handoffs(client) if x["id"] == h["id"])
    assert row["status"] == "종료" and row["next_contact"] is None                   # 종료 건은 날짜 없음


def test_old_provisional_priority_is_regraded_for_display(client):              # 02
    from sqlalchemy import create_engine, text
    hs = _handoffs(client)
    target = next(x for x in hs if x["priority"] != "1순위" and "매니저 판단" not in x["lead_types"])
    eng = create_engine(TEST_URL)
    with eng.begin() as c:
        c.execute(text("UPDATE sales_handoffs SET priority='medium', rules_version='provisional-B' WHERE id=:i"),
                  {"i": target["id"]})
    eng.dispose()
    after = _handoffs(client)
    row = next(x for x in after if x["id"] == target["id"])
    assert row["priority"] == target["priority"]                                     # 확정 규칙으로 다시 판정
    assert all(x["priority"].endswith("순위") for x in after)                        # 화면에 영어 값 없음
    from app.rules import lead_rules
    ranks = [lead_rules.rank_of(x["priority"]) for x in after]
    assert ranks == sorted(ranks)                                                    # 옛 값이 맨 뒤로 밀리지 않음


def test_manual_handover_leaves_who_requested_in_history(client):              # 15
    c = client.get("/api/sales/candidates", headers=H["ops"]).json()[0]
    h = client.post("/api/sales/handoffs/manual", headers=H["head"],
                    json={"participant_id": c["participant_id"], "event_id": c["event_id"], "reason": "현장 요청"}).json()
    hist = client.get(f"/api/sales/handoffs/{h['id']}/status-history", headers=H["sales"]).json()
    assert [(x["to"], x["changed_role"], x["note"]) for x in hist] == [("영업팀 요청", "head", "현장 요청")]


def test_sales_alerts_open_filtered_list(client):                                # 09
    items = {i["key"]: i["href"] for i in client.get("/api/notifications", headers=H["sales"]).json()["items"]}
    from urllib.parse import unquote
    if "handoff_overdue" in items:
        assert unquote(items["handoff_overdue"]) == "/sales?view=기한 초과"
    if "handoff_new" in items:
        assert unquote(items["handoff_new"]) == "/sales?view=인계 대기"
