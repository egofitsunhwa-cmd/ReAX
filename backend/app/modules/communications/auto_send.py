"""예약 자동 발송 스케줄러. 서버가 떠 있는 동안 일정 간격으로 점검한다.

- REAX_AUTO_SEND=0 이면 켜지 않는다 (테스트·오프라인). REAX_AUTO_SEND_INTERVAL(초, 기본 60)로 간격을 바꾼다.
- 점검은 행사별 '자동 발송' 설정이 켜진 행사만 대상으로 하고, 승인된 초안 중 예정 시각이 지난 것만 가상 발송한다 (NFR-013).
- 서버가 꺼져 있던 동안 지나간 예정은 다음 점검 때 한꺼번에 처리된다 (놓치지 않는다).
"""
from __future__ import annotations

import asyncio
import logging
import os

from app.modules.communications import thank_you

log = logging.getLogger(__name__)


def enabled() -> bool:
    return os.getenv("REAX_AUTO_SEND", "1") != "0"


def interval() -> float:
    try:
        return max(float(os.getenv("REAX_AUTO_SEND_INTERVAL", "60")), 1.0)
    except ValueError:
        return 60.0


async def loop(engine) -> None:
    while True:
        await asyncio.to_thread(thank_you.auto_send_tick, engine)
        await asyncio.sleep(interval())


def start(engine) -> "asyncio.Task | None":
    return asyncio.create_task(loop(engine)) if enabled() else None
