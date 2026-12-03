"""C: 영업 인계 영역 알림 — 상단바 알림(topbar.notifications)에 더할 건수.

김선화 님 알림 틀과 같은 방식: "지금 처리할 일"의 건수, 읽음 표시 없음. 일을 처리하면 숫자가 줄어든다.
 - 영업팀장: 리마인드 메일 발송 필요 — 다시 연락할 날이 된 고객 (보류 + 다시 연락할 날 <= 기준일, FR-141 ④). 연락 결과를 남기거나 상태를 바꾸면 줄어든다.
 - 운영 매니저: 영업팀 요청 — 영업팀이 아직 받지 않은 인계 요청 ('영업팀 요청' 상태, FR-214). 영업팀이 상태를 바꾸면 줄어든다.
   무엇을 셀지는 지원 님 확인 필요 — 지금은 (a) 영업팀이 아직 안 받은 요청.
새 인계("아직 연락하지 않은 영업 인계")와 기한 초과는 topbar 에 이미 있어 여기서 세지 않는다.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.sales import status_rules
from app.modules.sales.models import SalesHandoff

# (key, label, count, href, urgent) — topbar.notifications 의 add() 인자 순서
Alert = tuple[str, str, int, str, bool]


def for_role(db: Session, role: str, on: date) -> list[Alert]:
    if role == "sales":
        return [("follow_up_due", "리마인드 메일 발송 필요", len(status_rules.follow_ups_due(db, on)),
                 "/sales?tab=followups", True)]
    if role == "ops":
        waiting = db.scalar(select(func.count()).select_from(SalesHandoff).where(SalesHandoff.status == "영업팀 요청"))
        return [("sales_request_waiting", "영업팀 요청", waiting or 0, "/sales", False)]
    return []
