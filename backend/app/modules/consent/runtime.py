"""연락 기준 값을 실제 규칙에 반영 (FR-105 ③ 다른 규칙이 이 값을 읽게 하기).

- 발송 일정(감사 메일 시각, 맞춤 연락 기한·업무 시간, 쉬는 날, 미승인 알림 시각)은 communications/schedule.py 가 읽는다.
  바뀐 항목만 덮어쓰고, 바꾼 항목이 없으면 data/reference/send_schedule.json 값 그대로다.
- 미동의자 질문 답변 스위치는 초안을 만들 때 consent.criteria.get_value 로 읽는다.
값을 바꾸면 criteria.change/reset 이 refresh 를 부른다. 서버를 다시 켤 때는 lifespan 이 한 번 부른다.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.communications import schedule
from app.modules.consent.models import ContactCriterion

log = logging.getLogger(__name__)
# 실제 규칙에 연결된 항목 (화면에 '적용 중'으로 표시). 나머지는 값만 저장되고 해당 코드가 읽기 전까지는 표시용이다.
APPLIED_KEYS = frozenset({"thank_you_send_time", "approval_alert_time", "custom_target_days", "custom_max_days",
                          "business_hours_start", "business_hours_end", "holidays", "decliner_answer"})


def refresh(db: Session) -> None:
    changed = {r.key: r.value for r in db.scalars(select(ContactCriterion))}
    schedule.set_overrides(changed)


def refresh_from_engine(engine) -> None:
    """서버 시작 때. 마이그레이션 전이라 테이블이 없어도 서버는 켜진다."""
    try:
        with Session(engine) as db:
            refresh(db)
    except Exception as e:  # noqa: BLE001
        log.warning("연락 기준 반영 실패(기본값 사용): %s", type(e).__name__)
