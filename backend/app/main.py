"""ReAx 백엔드 — 현재 B 파트(관심사·콘텐츠·문안·영업 인계/결과) API.

실행:  cd backend && DATABASE_URL=... uvicorn app.main:app --reload
스키마: alembic upgrade head (B 테이블은 0004 마이그레이션)
문서:  http://localhost:8000/docs
"""
from __future__ import annotations

import app.core.config  # noqa: F401  (ai 패키지 경로)
from fastapi import FastAPI

from app.modules.communications.router import router as comm_router
from app.modules.content.router import router as content_router
from app.modules.sales.router import router as sales_router

app = FastAPI(title="ReAx API", version="0.1.0",
              description="행사 후속 관리 AX — B 파트: 관심사 분석·글 추천·메일 초안·영업 인계/결과 입력")
app.include_router(content_router)
app.include_router(comm_router)
app.include_router(sales_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
