"""공통 설정 (B 파트). 값은 환경 변수로 바꾼다.

이 모듈을 import 하면 저장소 최상위가 sys.path 에 들어가 독립 AI 패키지(ai/)를 불러올 수 있다.
"""
from __future__ import annotations

import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = Path(os.getenv("REAX_DATA_DIR", str(ROOT / "data" / "raw" / "가상데이터")))
EVENT_META_PATH = Path(os.getenv("REAX_EVENT_META", str(ROOT / "data" / "fixtures" / "event_meta.json")))


def as_of() -> date:
    """기준일 (NFR-031). 발송 기준일·발행일 검증에 쓴다.
    REAX_AS_OF 가 있으면 그 날짜(시연용으로 날짜를 고정할 때), 없으면 서울 기준 실제 오늘."""
    fixed = os.getenv("REAX_AS_OF", "").strip()
    return date.fromisoformat(fixed) if fixed else datetime.now(ZoneInfo("Asia/Seoul")).date()
