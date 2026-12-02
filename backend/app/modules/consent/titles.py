"""연락 기준의 임원 직함을 DB 연결을 모르는 코드(individual_reasons)가 읽는 입구 (FR-113·132).

몇 초 동안 기억해 두고(요청마다 DB 를 열지 않도록), 연락 기준이 바뀌면 criteria 가 invalidate() 를 불러 바로 반영한다.
DB 를 못 읽으면 직전 값 → 코드의 처음 값 순으로 쓴다.
"""
from __future__ import annotations

import time
from typing import Optional

_TTL = 5.0
_cache: dict = {"at": 0.0, "value": None}


def invalidate() -> None:
    _cache["at"] = 0.0


def exec_titles() -> set:
    now = time.monotonic()
    if _cache["value"] is not None and now - _cache["at"] < _TTL:
        return _cache["value"]
    from app.modules.consent import criteria
    value: Optional[set] = None
    try:
        from app.db.orm import session_factory
        with session_factory()() as db:
            value = set(criteria.get_value(db, "exec_titles"))
    except Exception:  # noqa: BLE001  DB 를 못 읽어도 메일 흐름은 멈추지 않는다
        value = _cache["value"] or set(criteria.BY_KEY["exec_titles"].default)
    _cache.update(at=now, value=value)
    return value
