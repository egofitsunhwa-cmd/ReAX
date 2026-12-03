"""B 파트 데모 실행 (scripts/seed_demo_data.py 다음에 실행).

  export DATABASE_URL='postgresql+psycopg://reax:local_password@127.0.0.1:5432/reax_demo'
  python scripts/seed_demo_data.py          # A: 마이그레이션 + 행사·참가자·설문·연락 적재
  python scripts/seed_b_demo.py             # B: 0004 마이그레이션 + 발행 글 → 관심사 → 초안 → 영업 인계

옵션: --issue-date 2026-10-05 (정기 콘텐츠 회차, 월요일)  --reset-b (B 테이블 내용만 비우고 다시 생성)
행사 자료·설문 링크가 비어 있으면 data/fixtures/event_meta.json 의 데모 링크를 채운다 (E05 설문은 FR-198 확인용으로 비움).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


def main(argv=None) -> dict:
    p = argparse.ArgumentParser(description="ReAx B 파트 데모 데이터 생성")
    p.add_argument("--issue-date", default="2026-10-05")
    p.add_argument("--reset-b", action="store_true")
    args = p.parse_args(argv)
    if not os.environ.get("DATABASE_URL"):
        p.error("로컬 개발 PostgreSQL의 DATABASE_URL을 설정해 주세요.")
    sys.path.insert(0, str(BACKEND))
    sys.path.insert(0, str(ROOT))

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import delete, func, select, update

    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")

    from app.db import b_models  # noqa: F401
    from app.db.orm import session_factory
    from app.db.schema import events
    from app.modules.communications import service as comm
    from app.modules.communications.models import AnswerEntry, ContentDelivery, Draft, DraftRevision
    from app.modules.content import service as content
    from app.modules.content.models import InterestEdit, InterestRecord
    from app.modules.participants.b_view import ParticipantView
    from app.modules.sales import service as sales
    from app.modules.sales.models import SalesHandoff, SalesResult
    from app.core.config import EVENT_META_PATH

    out: dict = {}
    with session_factory()() as db:
        if args.reset_b:
            for t in (SalesResult, SalesHandoff, ContentDelivery, DraftRevision, Draft, AnswerEntry, InterestEdit,
                      InterestRecord):
                db.execute(delete(t))
            db.commit()
        meta = json.loads(EVENT_META_PATH.read_text(encoding="utf-8"))
        filled = 0
        for ev_id, links in meta.get("events", {}).items():
            for col in ("materials_url", "survey_url"):
                if links.get(col):
                    r = db.execute(update(events).where(events.c.event_id == ev_id, events.c[col].is_(None))
                                   .values({col: links[col]}))
                    filled += r.rowcount
        db.commit()
        out["데모 링크 채움"] = filled
        src = ParticipantView(db.connection())
        if not src.events:
            raise SystemExit("행사 데이터가 없습니다. 먼저 python scripts/seed_demo_data.py 를 실행하세요.")
        from app.modules.communications.history import load_history
        files = sorted((ROOT / "data" / "raw" / "가상데이터").glob("00_행사목록*.xlsx"))
        if files:                                                    # 과거 감사 메일 발송 기록 (보낸 행사는 다시 보내지 않음)
            out["과거 발송 기록"] = load_history(db, files[0])
        out["발행 글 적재"] = content.seed_articles(db)
        out["저장된 AI 답 불러오기"] = content.load_llm_cache(db)  # API 키가 없어도 같은 관심사 분석 결과
        db.commit()
        out["관심사 분석"] = content.run_interests(db, src)
        out["누적 프로필"] = content.run_profiles(db, src)        # 참가자 상세의 관심사 추출·요약이 읽는 프로필
        for ev in sorted(src.events):
            out[f"감사 메일 {ev}"] = dict(comm.generate_thank_you(db, src, ev, "seed"))
            out[f"맞춤 연락 {ev}"] = dict(comm.generate_custom(db, src, ev, "seed"))
        out["정기 콘텐츠"] = dict(comm.generate_regular(db, src, date.fromisoformat(args.issue_date), "seed"))
        out["영업 인계"] = dict(sales.build_handoffs(db, src))
        out["초안 상태"] = {f"{k}/{s}": n for k, s, n in db.execute(
            select(Draft.kind, Draft.status, func.count()).group_by(Draft.kind, Draft.status))}
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return out


if __name__ == "__main__":
    main()
