"""B 파트 ORM 기반 — 팀 공통 metadata(app.db.schema)에 B 테이블을 함께 등록한다.

A의 테이블은 schema.py 의 Core Table, B의 테이블은 ORM 클래스이지만 같은 metadata 를 쓰므로
Alembic 은 하나의 스키마로 관리한다 (backend/alembic/env.py 에서 app.db.b_models 를 import).
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from app.db.schema import metadata
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    metadata = metadata


def now() -> datetime:
    return datetime.now(timezone.utc)


def make_engine(url: str | None = None):
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL must point to a PostgreSQL database.")
    return create_engine(url)


_SessionLocal = None


def session_factory():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=make_engine(), expire_on_commit=False)
    return _SessionLocal


def get_db():
    db = session_factory()()
    try:
        yield db
    finally:
        db.close()
