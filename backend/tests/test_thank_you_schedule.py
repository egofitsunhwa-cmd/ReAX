"""발송 일정 계산 (DB 없이). 메일 정책 v1.0 §3.1·§8: 행사 다음 날 09:00, 휴일이면 다음 영업일."""
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]

from app.modules.communications import schedule as S  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


def at(y, m, d):
    return S.scheduled_send_at(date(y, m, d)).strftime("%Y-%m-%d %a %H:%M")


def test_next_day_9am_on_business_day():
    assert at(2026, 7, 9) == "2026-07-10 Fri 09:00"
    assert at(2026, 8, 13) == "2026-08-14 Fri 09:00"


def test_weekend_and_holiday_move_to_next_business_day():
    assert at(2026, 7, 10) == "2026-07-13 Mon 09:00"        # 금요일 행사 → 토요일 → 월요일
    assert at(2026, 9, 24) == "2026-09-28 Mon 09:00"        # 추석(9/25)·연휴·주말을 건너뜀
    assert at(2026, 10, 8) == "2026-10-12 Mon 09:00"        # 한글날(10/9) 금요일, 주말
    assert at(2026, 2, 13) == "2026-02-19 Thu 09:00"        # 설 연휴(2/16~18)


def test_business_day_rules():
    assert S.is_business_day(date(2026, 7, 10)) and not S.is_business_day(date(2026, 7, 11))
    assert not S.is_business_day(date(2026, 9, 25))
    assert S.next_business_day(date(2026, 9, 25)) == date(2026, 9, 28)


def test_alert_is_30_minutes_before_send():
    assert S.approval_alert_at(S.scheduled_send_at(date(2026, 7, 9))).strftime("%H:%M") == "08:30"


def test_event_ended_and_overdue():
    assert not S.event_ended(date(2026, 7, 9), None, date(2026, 7, 9))      # 행사 당일은 아직
    assert S.event_ended(date(2026, 7, 9), None, date(2026, 7, 10))
    ended = datetime(2026, 7, 9, 17, 0, tzinfo=KST)
    assert S.event_ended(date(2026, 7, 9), ended, date(2026, 7, 9))         # 종료 시각이 있으면 그날부터
    sched = S.scheduled_send_at(date(2026, 7, 9))
    assert not S.is_overdue(sched, None, "ready", date(2026, 7, 10))        # 예정일 당일은 아직
    assert S.is_overdue(sched, None, "ready", date(2026, 7, 11))
    assert not S.is_overdue(sched, datetime.now(KST), "ready", date(2026, 7, 11))   # 보낸 뒤에는 해당 없음
    assert not S.is_overdue(sched, None, "excluded", date(2026, 7, 11))
