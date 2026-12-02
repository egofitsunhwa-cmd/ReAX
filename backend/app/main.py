import os
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from app.db.schema import events
from app.ingestion.event_roster import (
    RosterValidationError,
    load_roster,
    preview_roster,
    save_roster,
)
from app.ingestion.report import ImportReport
from app.ingestion.survey_import import (
    SurveyValidationError,
    import_survey_workbook,
    preview_survey_workbook,
)
from app.modules.interactions.records import (
    FieldNoteParticipantNotFound,
    add_field_note,
    recent_field_notes,
)
from app.modules.participants.merges import (
    InvalidMergeCandidate,
    MergeCandidateNotFound,
    OverlappingEventRecords,
    lock_participants,
    merge_candidates,
    merge_participants,
)
from app.modules.participants.queries import (
    event_attendees,
    event_summaries,
    event_summary,
    participant_detail,
    participant_list,
)
from app.modules.surveys.queries import contact_check_queue, unlinked_responses
from app.read_models import (
    Attendee,
    ContactCheckItem,
    EventDetail,
    FieldNote,
    FieldNoteCreate,
    ImportPreview,
    MergeCandidate,
    ParticipantDetail,
    ParticipantListItem,
    ParticipantMergeRequest,
    ParticipantMergeResult,
    RecentFieldNote,
    RosterImportResult,
    SurveyImportResult,
    UnlinkedSurvey,
)
from app.security.field_note_author import get_field_note_author
from app.security.merge_manager import require_merge_manager
from fastapi import Depends, FastAPI, HTTPException, Query, Request, UploadFile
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


app = FastAPI(title="ReAx Data API", lifespan=lifespan)
Database = Annotated[Connection, Depends(get_connection)]


def _xlsx_name(file: UploadFile, message: str) -> str:
    filename = file.filename or "upload"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=415, detail=message)
    return filename


@app.get("/api/events", response_model=list[EventDetail])
def read_events(conn: Database):
    return event_summaries(conn)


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


@app.get("/api/participants", response_model=list[ParticipantListItem])
def read_participants(conn: Database):
    return participant_list(conn)


@app.get("/api/surveys/unlinked", response_model=list[UnlinkedSurvey])
def read_unlinked_surveys(conn: Database):
    return unlinked_responses(conn)


@app.get(
    "/api/participants/merge-candidates",
    response_model=list[MergeCandidate],
    dependencies=[Depends(require_merge_manager)],
)
def read_merge_candidates(conn: Database):
    return merge_candidates(conn)


@app.post(
    "/api/participants/merge",
    response_model=ParticipantMergeResult,
    dependencies=[Depends(require_merge_manager)],
    responses={
        404: {"description": "Participant not found"},
        409: {"description": "Overlapping event records require confirmation"},
    },
)
def confirm_participant_merge(payload: ParticipantMergeRequest, request: Request):
    try:
        return merge_participants(
            request.app.state.db_engine,
            payload.first_id,
            payload.second_id,
            keep_representative_event_records=payload.keep_representative_event_records,
        )
    except MergeCandidateNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidMergeCandidate as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OverlappingEventRecords as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "event_id": exc.event_id,
                "representative_participant_id": str(exc.representative_id),
            },
        ) from exc


@app.get("/api/participants/{participant_id}", response_model=ParticipantDetail)
def read_participant(participant_id: UUID, conn: Database):
    result = participant_detail(conn, participant_id=participant_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Participant not found.")
    return result


@app.post(
    "/api/events/{event_id}/roster",
    response_model=RosterImportResult,
    responses={
        404: {"description": "Event not found"},
        415: {"description": "Expected an XLSX file"},
    },
)
def upload_roster(
    event_id: str, file: UploadFile, conn: Database, skip_invalid: bool = False
):
    filename = _xlsx_name(file, ".xlsx 명단 파일을 업로드해 주세요.")
    report = ImportReport() if skip_invalid else None
    try:
        with conn.begin():
            if (
                conn.scalar(
                    select(events.c.event_id).where(events.c.event_id == event_id)
                )
                is None
            ):
                raise HTTPException(status_code=404, detail="Event not found.")
            roster = load_roster(file.file, source_name=filename, report=report)
            lock_participants(conn)
            counts = save_roster(conn, event_id, roster, filename, report=report)
            return {**counts, "event": event_summary(conn, event_id)}
    except RosterValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "row": exc.row},
        ) from exc


@app.post(
    "/api/surveys/import",
    response_model=SurveyImportResult,
    responses={415: {"description": "Expected an XLSX file"}},
)
def upload_surveys(file: UploadFile, request: Request, skip_invalid: bool = False):
    filename = _xlsx_name(file, ".xlsx 설문 파일을 업로드해 주세요.")
    try:
        return import_survey_workbook(
            request.app.state.db_engine,
            file.file,
            source_name=filename,
            report=ImportReport() if skip_invalid else None,
        )
    except SurveyValidationError as exc:
        raise HTTPException(
            status_code=422, detail={"message": str(exc), "row": exc.row}
        ) from exc


@app.post(
    "/api/events/{event_id}/roster/validate",
    response_model=ImportPreview,
    responses={
        404: {"description": "Event not found"},
        415: {"description": "Expected an XLSX file"},
    },
)
def validate_roster(event_id: str, file: UploadFile, request: Request):
    filename = _xlsx_name(file, ".xlsx 명단 파일을 업로드해 주세요.")
    engine = request.app.state.db_engine
    with engine.connect() as conn:
        if (
            conn.scalar(select(events.c.event_id).where(events.c.event_id == event_id))
            is None
        ):
            raise HTTPException(status_code=404, detail="Event not found.")
    try:
        return preview_roster(engine, event_id, file.file, source_name=filename)
    except RosterValidationError as exc:
        raise HTTPException(
            status_code=422, detail={"message": str(exc), "row": exc.row}
        ) from exc


@app.post(
    "/api/surveys/validate",
    response_model=ImportPreview,
    responses={415: {"description": "Expected an XLSX file"}},
)
def validate_surveys(file: UploadFile, request: Request):
    filename = _xlsx_name(file, ".xlsx 설문 파일을 업로드해 주세요.")
    try:
        return preview_survey_workbook(
            request.app.state.db_engine, file.file, source_name=filename
        )
    except SurveyValidationError as exc:
        raise HTTPException(
            status_code=422, detail={"message": str(exc), "row": exc.row}
        ) from exc


@app.get("/api/surveys/contact-check", response_model=list[ContactCheckItem])
def read_contact_check(conn: Database, event_id: str | None = None):
    return contact_check_queue(conn, event_id)


@app.get("/api/field-notes/recent", response_model=list[RecentFieldNote])
def read_recent_field_notes(conn: Database, limit: Annotated[int, Query(ge=1, le=50)] = 5):
    return recent_field_notes(conn, limit)


@app.post(
    "/api/events/{event_id}/participants/{participant_id}/notes",
    response_model=FieldNote,
    status_code=201,
    responses={
        401: {"description": "Missing or invalid author credentials"},
        404: {"description": "Participant is not registered for the event"},
        503: {"description": "Field note authentication is unavailable"},
    },
)
def create_field_note(
    event_id: str,
    participant_id: UUID,
    note: FieldNoteCreate,
    request: Request,
    author_id: Annotated[str, Depends(get_field_note_author)],
):
    try:
        return add_field_note(
            request.app.state.db_engine,
            event_id,
            participant_id,
            author_id,
            note.message,
            (note.commitment or "").strip() or None,
        )
    except FieldNoteParticipantNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
