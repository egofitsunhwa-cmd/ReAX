"""C: 영업 인계 영역 알림 — 상단바 알림(topbar.notifications)에 더할 건수.

김선화 님 알림 틀과 같은 방식: "지금 처리할 일"의 건수, 읽음 표시 없음. 일을 처리하면 숫자가 줄어든다.
 - 영업팀장: 다시 연락 필요 — 다시 연락할 날이 된 고객 (보류 + 다시 연락할 날 <= 기준일, FR-141 ④). 연락 결과를 남기거나 상태를 바꾸면 줄어든다.
 - 영업팀장: 영업팀 요청 — 매니저·본부장이 영업팀에 요청한 건 ('영업팀 요청' 상태). 영업팀이 상태를 바꾸면 줄어든다 (12-03 마무리).
 - 운영 매니저: 영업 결과 도착 — 최근 7일 안에 영업팀장이 연락 결과를 입력한 건 (12-03 마무리).
 - 운영 매니저: 연락 기준 요청 결과 — 본부장이 적용·반려한 변경 요청 (처리 뒤 7일 동안). 연락 기준 화면 '내 변경 요청'으로 간다.
 - 운영 매니저: 영업팀 요청 — 영업팀이 아직 받지 않은 인계 요청 ('영업팀 요청' 상태, FR-214). 영업팀이 상태를 바꾸면 줄어든다.
   무엇을 셀지는 지원 님 확인 필요 — 지금은 (a) 영업팀이 아직 안 받은 요청.
새 인계("아직 연락하지 않은 영업 인계")와 기한 초과는 topbar 에 이미 있어 여기서 세지 않는다.
"""
from __future__ import annotations

from datetime import date
from urllib.parse import quote

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.consent import criteria
from app.modules.sales import status_rules
from app.modules.sales.models import SalesHandoff

# (key, label, count, href, urgent) — topbar.notifications 의 add() 인자 순서
Alert = tuple[str, str, int, str, bool]


def for_role(db: Session, role: str, on: date) -> list[Alert]:
    requested = db.scalar(select(func.count()).select_from(SalesHandoff).where(SalesHandoff.status == "영업팀 요청")) or 0
    if role == "sales":
        return [("follow_up_due", "다시 연락 필요", len(status_rules.follow_ups_due(db, on)), "/sales?tab=followups", True),
                ("sales_requested", "영업팀 요청", requested, view("영업팀 요청"), True)]
    if role == "ops":
        return [("sales_request_waiting", "영업팀 요청", requested, view("영업팀 요청"), False),
                ("sales_result_new", "영업 결과 도착", status_rules.results_new_count(db), view("결과 도착"), False),
                # 연락 기준 변경 요청이 적용·반려되면 매니저에게 알림 (최근 7일, 읽음 기록 없음)
                ("criteria_request_results", "연락 기준 요청 결과", criteria.recent_results(db), "/contact-criteria#my-requests", False)]
    return []


def view(name: str) -> str:
    """영업 인계 화면을 그 상태만 걸러서 연다 (?view=)."""
    return f"/sales?view={quote(name)}"
