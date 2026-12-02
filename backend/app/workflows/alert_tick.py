"""FR-125 승인 지연 알림 주기 점검. 서버가 떠 있는 동안 일정 간격으로 run_alerts 를 부른다.

- REAX_APPROVAL_ALERTS=0 이면 켜지 않는다. 간격은 REAX_APPROVAL_ALERT_INTERVAL(초, 기본 300).
- 첫 점검은 간격만큼 기다린 뒤에 한다 (서버를 켜자마자 테스트 DB 를 건드리지 않게).
- 같은 메일·같은 단계는 한 번만 알리므로 여러 번 돌아도 중복되지 않는다.
"""
from __future__ import annotations

import asyncio
import logging
import os

from sqlalchemy.orm import Session

log = logging.getLogger(__name__)


def enabled() -> bool:
    return os.getenv("REAX_APPROVAL_ALERTS", "1") != "0"


def interval() -> float:
    try:
        return max(float(os.getenv("REAX_APPROVAL_ALERT_INTERVAL", "300")), 5.0)
    except ValueError:
        return 300.0


def tick(engine) -> int:
    from app.modules.participants.b_view import ParticipantView
    from app.workflows.sending import run_alerts
    try:
        with Session(engine, expire_on_commit=False) as db:
            return run_alerts(db, ParticipantView(db.connection())).get("created", 0)
    except Exception:                                       # 점검 실패가 서버를 멈추지 않게
        log.exception("승인 지연 알림 점검 실패")
        return 0


async def loop(engine) -> None:
    while True:
        await asyncio.sleep(interval())
        await asyncio.to_thread(tick, engine)


def start(engine) -> "asyncio.Task | None":
    return asyncio.create_task(loop(engine)) if enabled() else None
