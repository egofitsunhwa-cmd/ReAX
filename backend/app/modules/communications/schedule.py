"""감사 메일 발송 일정·기한 규칙 (FR-057·059·063). 값은 data/reference/send_schedule.json 에 있다.

시각 계산만 한다. 실제 발송은 하지 않는다 (NFR-013 가상 발송).
"""
from __future__ import annotations

import app.core.config as config  # noqa: F401  (ROOT·ai 패키지 경로)

import json
from datetime import date, datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from app.core.config import ROOT, as_of

_FILE = json.loads((ROOT / "data" / "reference" / "send_schedule.json").read_text(encoding="utf-8"))
_POLICY = _FILE["thank_you"]
HOLIDAYS = {date.fromisoformat(x) for x in _FILE.get("holidays", [])}
TZ = ZoneInfo(_POLICY["timezone"])


def is_business_day(d: date) -> bool:
    """영업일: 평일이면서 공휴일이 아닌 날 (정책 §8)."""
    return d.weekday() < 5 and d not in HOLIDAYS


def next_business_day(d: date) -> date:
    """d 가 영업일이면 d, 아니면 다음 영업일."""
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def scheduled_send_at(event_date: date) -> datetime:
    """FR-059 감사 메일은 행사 다음 날 09:00에 한 번. 그날이 휴일이면 다음 영업일 (메일 정책 §3.1)."""
    d = next_business_day(event_date + timedelta(days=_POLICY["days_after_event"]))
    return datetime.combine(d, time(_POLICY["hour"], _POLICY["minute"]), tzinfo=TZ)


def now() -> datetime:
    """현재 시각(KST). 시연 기준일(REAX_AS_OF)의 날짜에 지금의 시각을 붙인다 — 그래야 '예정 시각(09:00)이 됐는가'를 시각까지 판단할 수 있다."""
    return datetime.combine(as_of(), datetime.now(TZ).timetz())


def is_due(scheduled: Optional[datetime]) -> bool:
    """예정 시각이 지났는가 (예정이 없으면 바로 보낼 수 있다)."""
    return scheduled is None or scheduled <= now()


def approval_alert_at(scheduled: datetime) -> datetime:
    """발송 시각 30분 전(08:30)까지 미승인이면 알림 대상 (정책 §3.1)."""
    return scheduled - timedelta(minutes=_POLICY.get("alert_minutes_before", 30))


def event_ended(event_date: date, ended_at: Optional[datetime], today: date) -> bool:
    """FR-057 행사가 끝났는가. 종료 시각이 있으면 그것을, 없으면 행사일이 오늘보다 이전인지로 판단한다."""
    if ended_at is not None:
        return ended_at.astimezone(TZ).date() <= today
    return event_date < today


def is_overdue(scheduled: Optional[datetime], sent_at: Optional[datetime], status: str, today: date) -> bool:
    """FR-063 발송 예정일이 지났는데 아직 발송 처리되지 않은 초안. 발송 제외(excluded)는 해당 없음."""
    if scheduled is None or sent_at is not None or status == "excluded":
        return False
    return scheduled.astimezone(TZ).date() < today


def overdue_days(scheduled: Optional[datetime], today: date) -> int:
    return max((today - scheduled.astimezone(TZ).date()).days, 0) if scheduled else 0


MAX_SENDS = _POLICY["max_sends_per_participant"]


# ---------------------------------------------------------------- 맞춤 연락·답변 메일 (FR-069·070, 정책 §3.2)
_CUSTOM = _FILE["custom"]
_REGULAR = _FILE["regular"]
_NEWS = _FILE["newsletter"]


def add_business_days(d: date, n: int) -> date:
    """d 다음 날부터 영업일 n일째 날짜 (주말·공휴일 제외)."""
    while n > 0:
        d += timedelta(days=1)
        if is_business_day(d):
            n -= 1
    return d


def custom_target_at(event_date: date) -> datetime:
    """FR-069 목표: 행사 후 영업일 3일째 09:00 (주말 제외 72시간 기준)."""
    d = add_business_days(event_date, _CUSTOM["business_days_target"])
    return datetime.combine(d, time(_CUSTOM["hour"], _CUSTOM["minute"]), tzinfo=TZ)


def custom_deadline_at(event_date: date) -> datetime:
    """FR-070 최대: 행사 후 7일 이내. 그날 영업 종료(18:00)까지."""
    return datetime.combine(event_date + timedelta(days=_CUSTOM["max_days_after_event"]), time(18, 0), tzinfo=TZ)


def custom_alert_at(scheduled: datetime) -> datetime:
    """발송 하루 전 알림 (정책 §3.2)."""
    return scheduled - timedelta(days=1)


REPEAT_BLOCK_DAYS = _CUSTOM["repeat_block_days"]


# ---------------------------------------------------------------- 정기 콘텐츠·뉴스레터 (정책 §3.4·3.5)
def regular_send_at(issue: date) -> datetime:
    """정기 콘텐츠 회차(월요일) 09:00. 그날이 휴일이면 다음 영업일."""
    d = next_business_day(issue)
    return datetime.combine(d, time(_REGULAR["hour"], _REGULAR["minute"]), tzinfo=TZ)


def regular_alert_at(issue: date) -> datetime:
    """직전 금요일 15:00까지 미승인이면 알림 대상."""
    d = issue - timedelta(days=(issue.weekday() - _REGULAR["alert_weekday"]) % 7 or 7)
    return datetime.combine(d, time(_REGULAR["alert_hour"], _REGULAR["alert_minute"]), tzinfo=TZ)


def is_newsletter_day(d: date) -> bool:
    """매월 첫째 월요일 (정책 §3.5)."""
    return d.weekday() == _NEWS["nth_weekday"] and (d.day - 1) // 7 + 1 == _NEWS["nth"]


def newsletter_window(issue: date) -> tuple[date, date]:
    """뉴스레터에 담는 글의 발행 기간: 전월 1일 ~ 말일."""
    end = issue.replace(day=1)
    start = (end - timedelta(days=1)).replace(day=1)
    return start, end


NEWSLETTER_MAX = _NEWS["max_articles"]
REGULAR_MAX = _REGULAR["max_articles"]
