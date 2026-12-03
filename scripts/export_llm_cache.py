"""내 DB 에 저장된 AI 답을 data/fixtures/llm_cache.json 으로 내보낸다. 이 파일이 있으면 API 키 없이도 같은 분석 결과가 나온다.

  DATABASE_URL=... python scripts/export_llm_cache.py

저장소가 공개되어 있으므로 가상데이터 DB 에서만 실행한다. 이메일·API 키 모양이나 참가자 이름·회사명이 보이면 저장하지 않고 멈춘다.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]


def main() -> int:
    from sqlalchemy import select

    from ai.clients.llm import DEFAULT_MODELS, LLMClient
    from app.db import b_models  # noqa: F401
    from app.db.orm import session_factory
    from app.db.schema import participants
    from app.modules.content import service as content
    from app.modules.content.models import LLMAnalysisCache

    with session_factory()() as db:
        entries = {r.key: r.result for r in db.scalars(select(LLMAnalysisCache).order_by(LLMAnalysisCache.key))}
        people = db.execute(select(participants)).mappings().all()
    text = json.dumps(entries, ensure_ascii=False)
    private = {str(p[c]).strip() for p in people for c in participants.c.keys()
               if c in ("name", "email", "normalized_email", "company_name_raw", "company_name_normalized") and p[c] and len(str(p[c]).strip()) >= 3}
    found = [v for v in private if v in text]
    if re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text) or re.search(r"sk-[A-Za-z0-9_-]{16,}", text) or found:
        print(f"저장하지 않음: 이메일·키 모양 또는 참가자 정보 {len(found)}건이 보입니다.")
        return 1
    model = LLMClient().model or DEFAULT_MODELS["openai"]
    content.LLM_CACHE_PATH.write_text(json.dumps({"model": model, "entries": entries}, ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8")
    print(f"{len(entries)}건 저장: {content.LLM_CACHE_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
