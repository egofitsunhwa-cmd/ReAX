"""ReAx 백엔드 — 데이터 API(팀) + B 파트(관심사·콘텐츠·문안·영업 인계/결과) API.

실행:  cd backend && DATABASE_URL=... uvicorn app.main:app --reload
문서:  http://localhost:8000/docs
"""
import os
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

import app.core.config  # noqa: F401  (ai 패키지 경로)
from app.db.schema import events
from app.ingestion.event_roster import RosterValidationError, load_roster, save_roster
from app.modules.communications.router import router as comm_router
from app.modules.content.router import router as content_router
from app.modules.content.service import stored_interest_profile
from app.modules.participants.merges import lock_participants
from app.modules.participants.queries import (
    event_attendees,
    event_summary,
    participant_detail,
)
from app.modules.sales.router import router as sales_router
from app.read_models import Attendee, EventDetail, ParticipantDetail, RosterImportResult
from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from sqlalchemy import Connection, create_engine, select


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Set DATABASE_URL before starting the ReAx API.")
    engine = create_engine(database_url)
    app.state.db_engine = engine
    try:
        yield
    finally:
        engine.dispose()


def get_connection(request: Request) -> Iterator[Connection]:
    with request.app.state.db_engine.connect() as connection:
        yield connection


app = FastAPI(title="ReAx API", version="0.1.0", lifespan=lifespan)
app.include_router(content_router)
app.include_router(comm_router)
app.include_router(sales_router)
Database = Annotated[Connection, Depends(get_connection)]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/events/{event_id}", response_model=EventDetail)
def read_event(event_id: str, conn: Database):
    result = event_summary(conn, event_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Event not found.")
    return result


@app.get("/api/events/{event_id}/attendees", response_model=list[Attendee])
def read_attendees(event_id: str, conn: Database):
    if (
        conn.scalar(select(events.c.event_id).where(events.c.event_id == event_id))
        is None
    ):
        raise HTTPException(status_code=404, detail="Event not found.")
    return event_attendees(conn, event_id)


@app.get("/api/participants/{participant_id}", response_model=ParticipantDetail)
def read_participant(participant_id: UUID, conn: Database):
    result = participant_detail(conn, participant_id=participant_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Participant not found.")
    # 병합 전 ID로 조회해도 대표 프로필 기준으로 관심사 프로필을 붙인다 (읽기 전용)
    return {**result, "interest_profile": stored_interest_profile(conn, result["participant_id"])}


@app.post(
    "/api/events/{event_id}/roster",
    response_model=RosterImportResult,
    responses={
        404: {"description": "Event not found"},
        415: {"description": "Expected an XLSX file"},
    },
)
def upload_roster(event_id: str, file: UploadFile, conn: Database):
    filename = file.filename or "upload"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=415, detail=".xlsx 명단 파일을 업로드해 주세요."
        )
    try:
        with conn.begin():
            if (
                conn.scalar(
                    select(events.c.event_id).where(events.c.event_id == event_id)
                )
                is None
            ):
                raise HTTPException(status_code=404, detail="Event not found.")
            roster = load_roster(file.file, source_name=filename)
            lock_participants(conn)
            counts = save_roster(conn, event_id, roster, filename)
            return {**counts, "event": event_summary(conn, event_id)}
    except RosterValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "row": exc.row},
        ) from exc
