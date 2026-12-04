"""ReAx 백엔드 — 데이터 API(팀) + B 파트(관심사·콘텐츠·문안·영업 인계/결과) API.

실행:  cd backend && DATABASE_URL=... uvicorn app.main:app --reload
문서:  http://localhost:8000/docs
"""
import asyncio
import os
import re
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

import app.core.config  # noqa: F401  (ai 패키지 경로)
from app.db.schema import events
from app.ingestion.contact_import import import_contacts, preview_contacts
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
from app.modules.communications.router import router as comm_router
from app.modules.communications.auto_send import start as start_auto_send
from app.modules.consent.recheck import auto_recheck
from app.modules.consent.install import install as install_consent_policy
from app.modules.consent.router import recheck_router as consent_recheck_router, router as consent_router
from app.modules.content.router import router as content_router
from app.modules.content.service import auto_analyze, startup_analyze, stored_interest_profile
from app.modules.interactions.records import (
    FieldNoteParticipantNotFound,
    add_field_note,
    recent_field_notes,
    update_field_note,
)
from app.modules.participants.contact_checks import open_checks, resolve_check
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
from app.modules.reporting.router import router as reports_router
from app.modules.sales.leads import auto_handoff
from app.modules.sales.leads_router import router as sales_leads_router
from app.modules.sales.router import router as sales_router
from app.modules.topbar.router import router as topbar_router
from app.security.bootstrap import bootstrap_dev_login
from app.security.router import router as auth_router
from app.security.roles import Actor, get_actor, require
from app.modules.user_admin.router import router as users_router
from app.workflows.alert_tick import start as start_approval_alerts
from app.workflows.router import router as approvals_router
from app.workflows.sending_router import router as sending_router
from app.modules.surveys.queries import (
    contact_check_queue, managed_contact_checks, unlinked_responses, update_contact_email,
)
from app.read_models import (
    Attendee,
    ContactCheckItem,
    ContactEmailUpdate,
    ManagedContactCheckItem,
    EventDetail,
    FieldNote,
    FieldNoteCreate,
    FieldNoteUpdate,
    ImportPreview,
    MergeCandidate,
    ParticipantDetail,
    ParticipantListItem,
    ParticipantMergeRequest,
    ParticipantMergeResult,
    RecentFieldNote,
    RosterImportResult,
    RosterContactCheckItem,
    SurveyImportResult,
    UnlinkedSurvey,
    UnlinkedSurveyAnswers,
)
from app.security.field_note_author import get_field_note_author
from app.security.merge_manager import require_merge_manager
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from pydantic import HttpUrl, StringConstraints
from sqlalchemy import Connection, create_engine, select


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Set DATABASE_URL before starting the ReAx API.")
    engine = create_engine(database_url)
    app.state.db_engine = engine
    bootstrap_dev_login(engine, database_url)    # 내 컴퓨터 DB 일 때만: 로그인 비밀키·데모 계정 자동 준비 (REAX_DEV_BOOTSTRAP=0 으로 끔)
    install_consent_policy()                       # 내 영역(수신 동의 판단)을 김선화 코드 자리에 갈아 끼움. REAX_CONSENT_POLICY=legacy 면 건너뜀
    auto_send_task = start_auto_send(engine)      # 감사 메일 예약 자동 발송 (승인된 초안만, REAX_AUTO_SEND=0 으로 끔)
    alert_task = start_approval_alerts(engine)    # C: 승인 지연 알림 점검 (FR-125, REAX_APPROVAL_ALERTS=0 으로 끔)
    catch_up = asyncio.get_running_loop().run_in_executor(None, startup_analyze, engine)   # 빠진 관심사 분석 채우기 (REAX_STARTUP_ANALYZE=0 으로 끔)
    try:
        yield
    finally:
        if auto_send_task:
            auto_send_task.cancel()
        await catch_up
        if alert_task:
            alert_task.cancel()
        engine.dispose()


def get_connection(request: Request) -> Iterator[Connection]:
    with request.app.state.db_engine.connect() as connection:
        yield connection


app = FastAPI(title="ReAx API", version="0.1.0", lifespan=lifespan)
app.include_router(content_router)
app.include_router(comm_router)
app.include_router(sales_router)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(consent_router)
app.include_router(consent_recheck_router)
app.include_router(approvals_router)
app.include_router(sending_router)
app.include_router(sales_leads_router)
app.include_router(reports_router)
app.include_router(topbar_router)
Database = Annotated[Connection, Depends(get_connection)]
LOGIN = [Depends(get_actor)]                    # 로그인한 사용자만 조회 (FR-169, NFR-007)
UPLOAD = [Depends(require("head", "ops"))]      # 명단·설문 등록은 본부장·운영 매니저만 (FR-168·173)


def _xlsx_name(file: UploadFile, message: str) -> str:
    filename = file.filename or "upload"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=415, detail=message)
    return filename


@app.get("/api/events", dependencies=LOGIN, response_model=list[EventDetail])
def read_events(conn: Database):
    return event_summaries(conn)


@app.post("/api/events", response_model=EventDetail, status_code=201)
def create_event(
    conn: Database,
    actor: Annotated[Actor, Depends(require("head", "ops"))],
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), Form()],
    event_date: Annotated[date, Form()],
    event_type: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), Form()],
    event_format: Annotated[Literal["오프라인", "온라인"], Form()],
    participant_count: Annotated[int, Form(ge=0, le=2_147_483_647)],
    materials_url: Annotated[HttpUrl | None, Form()] = None,
    survey_url: Annotated[HttpUrl | None, Form()] = None,
):
    with conn.begin():
        conn.exec_driver_sql("LOCK TABLE events IN SHARE ROW EXCLUSIVE MODE")
        event_numbers = (
            int(value[1:]) for value in conn.scalars(select(events.c.event_id))
            if re.fullmatch(r"E[0-9]+", value)
        )
        event_id = f"E{max(event_numbers, default=0) + 1:02d}"
        conn.execute(events.insert().values(
            event_id=event_id,
            name=name,
            event_date=event_date,
            event_type=event_type,
            event_format=event_format,
            reported_attendance_count=participant_count,
            materials_url=str(materials_url) if materials_url else None,
            survey_url=str(survey_url) if survey_url else None,
        ))
        return event_summary(conn, event_id)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/events/{event_id}", dependencies=LOGIN, response_model=EventDetail)
def read_event(event_id: str, conn: Database):
    result = event_summary(conn, event_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Event not found.")
    return result


@app.get("/api/events/{event_id}/attendees", dependencies=LOGIN, response_model=list[Attendee])
def read_attendees(event_id: str, conn: Database):
    if (
        conn.scalar(select(events.c.event_id).where(events.c.event_id == event_id))
        is None
    ):
        raise HTTPException(status_code=404, detail="Event not found.")
    return event_attendees(conn, event_id)


@app.get("/api/participants", dependencies=LOGIN, response_model=list[ParticipantListItem])
def read_participants(conn: Database):
    return participant_list(conn)


@app.get("/api/surveys/unlinked", dependencies=LOGIN, response_model=list[UnlinkedSurvey])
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


@app.get("/api/participants/roster-contact-checks", response_model=list[RosterContactCheckItem])
def read_roster_contact_checks(conn: Database, actor: Annotated[Actor, Depends(require("head", "ops"))]):
    return open_checks(conn)


@app.put("/api/participants/roster-contact-checks/{check_id}")
def save_roster_contact_email(
    check_id: UUID, body: ContactEmailUpdate, conn: Database,
    actor: Annotated[Actor, Depends(require("head", "ops"))],
):
    try:
        with conn.begin():
            if not resolve_check(conn, check_id, body.email):
                raise HTTPException(status_code=404, detail="확인할 명단 행을 찾을 수 없습니다.")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"updated": True}


@app.get("/api/participants/{participant_id}", dependencies=LOGIN, response_model=ParticipantDetail)
def read_participant(participant_id: UUID, conn: Database):
    result = participant_detail(conn, participant_id=participant_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Participant not found.")
    # 병합 전 ID로 조회해도 대표 프로필 기준으로 관심사 프로필을 붙인다 (읽기 전용)
    return {**result, "interest_profile": stored_interest_profile(conn, result["participant_id"])}


@app.post(
    "/api/events/{event_id}/roster", dependencies=UPLOAD,
    response_model=RosterImportResult,
    responses={
        404: {"description": "Event not found"},
        415: {"description": "Expected an XLSX file"},
    },
)
def upload_roster(
    event_id: str,
    file: UploadFile,
    conn: Database,
    background: BackgroundTasks,
    request: Request,
    skip_invalid: bool = False,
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
            # 새 신청자의 관심사 분석은 응답 후 백그라운드에서 (실패해도 업로드는 성공)
            background.add_task(auto_analyze, request.app.state.db_engine, event_id)
            # 명단을 다시 올리면 사유가 풀린 사람의 초안을 자동으로 만든다 (FR-106 ③)
            background.add_task(auto_recheck, request.app.state.db_engine, event_id)
            background.add_task(auto_handoff, request.app.state.db_engine, event_id)  # C: 바로 인계 (FR-136)
            return {**counts, "event": event_summary(conn, event_id)}
    except RosterValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "row": exc.row},
        ) from exc


@app.post(
    "/api/surveys/import", dependencies=UPLOAD,
    response_model=SurveyImportResult,
    responses={415: {"description": "Expected an XLSX file"}},
)
def upload_surveys(
    file: UploadFile,
    request: Request,
    background: BackgroundTasks,
    skip_invalid: bool = False,
):
    filename = _xlsx_name(file, ".xlsx 설문 파일을 업로드해 주세요.")
    try:
        result = import_survey_workbook(
            request.app.state.db_engine,
            file.file,
            source_name=filename,
            report=ImportReport() if skip_invalid else None,
        )
        # 새 설문이 연결된 사람의 관심사를 백그라운드에서 다시 분석 (입력이 같은 사람은 건너뜀)
        background.add_task(auto_analyze, request.app.state.db_engine, None)
        background.add_task(auto_recheck, request.app.state.db_engine, None)   # FR-106 ③
        background.add_task(auto_handoff, request.app.state.db_engine, None)  # C: 설문 연락 희망 바로 인계 (FR-128·136)
        return result
    except SurveyValidationError as exc:
        raise HTTPException(
            status_code=422, detail={"message": str(exc), "row": exc.row}
        ) from exc


@app.post(
    "/api/events/{event_id}/roster/validate", dependencies=UPLOAD,
    response_model=ImportPreview,
    responses={
        404: {"description": "Event not found"},
        415: {"description": "Expected an XLSX file"},
    },
)
def validate_roster(event_id: str, file: UploadFile, request: Request, include_standardized: bool = False):
    filename = _xlsx_name(file, ".xlsx 명단 파일을 업로드해 주세요.")
    engine = request.app.state.db_engine
    with engine.connect() as conn:
        if (
            conn.scalar(select(events.c.event_id).where(events.c.event_id == event_id))
            is None
        ):
            raise HTTPException(status_code=404, detail="Event not found.")
    try:
        return preview_roster(engine, event_id, file.file, source_name=filename, include_standardized=include_standardized)
    except RosterValidationError as exc:
        raise HTTPException(
            status_code=422, detail={"message": str(exc), "row": exc.row}
        ) from exc


@app.post(
    "/api/surveys/validate", dependencies=UPLOAD,
    response_model=ImportPreview,
    responses={415: {"description": "Expected an XLSX file"}},
)
def validate_surveys(file: UploadFile, request: Request, include_standardized: bool = False):
    filename = _xlsx_name(file, ".xlsx 설문 파일을 업로드해 주세요.")
    try:
        return preview_survey_workbook(
            request.app.state.db_engine, file.file, source_name=filename, include_standardized=include_standardized
        )
    except SurveyValidationError as exc:
        raise HTTPException(
            status_code=422, detail={"message": str(exc), "row": exc.row}
        ) from exc


@app.post("/api/contacts/validate", response_model=ImportPreview)
def validate_contacts(file: UploadFile, request: Request, actor: Annotated[Actor, Depends(require("head", "ops"))]):
    filename = _xlsx_name(file, ".xlsx 연락 기록 파일을 업로드해 주세요.")
    try:
        return preview_contacts(request.app.state.db_engine, file.file, source_name=filename)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/contacts/import")
def upload_contacts(file: UploadFile, request: Request, actor: Annotated[Actor, Depends(require("head", "ops"))]):
    filename = _xlsx_name(file, ".xlsx 연락 기록 파일을 업로드해 주세요.")
    try:
        return import_contacts(request.app.state.db_engine, file.file, source_name=filename, report=ImportReport())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/surveys/unlinked/answers", response_model=list[UnlinkedSurveyAnswers])
def read_unlinked_survey_answers(conn: Database, actor: Annotated[Actor, Depends(get_actor)]):
    return unlinked_responses(conn, include_answers=True)


@app.get("/api/surveys/contact-check", dependencies=LOGIN, response_model=list[ContactCheckItem])
def read_contact_check(conn: Database, event_id: str | None = None):
    return contact_check_queue(conn, event_id)


@app.get("/api/surveys/contact-check/managed", response_model=list[ManagedContactCheckItem])
def read_managed_contacts(conn: Database, actor: Annotated[Actor, Depends(require("head", "ops"))]):
    return managed_contact_checks(conn)


@app.put("/api/surveys/contact-check/{response_id}")
def save_contact_email(
    response_id: UUID,
    body: ContactEmailUpdate,
    conn: Database,
    actor: Annotated[Actor, Depends(require("head", "ops"))],
):
    try:
        with conn.begin():
            if not update_contact_email(conn, response_id, body.email):
                raise HTTPException(status_code=404, detail="수정할 연락처 확인 건을 찾을 수 없습니다.")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"updated": True}


@app.get("/api/field-notes/recent", dependencies=LOGIN, response_model=list[RecentFieldNote])
def read_recent_field_notes(conn: Database, limit: Annotated[int, Query(ge=1, le=50)] = 5):
    return recent_field_notes(conn, limit)


@app.put("/api/field-notes/{note_id}", response_model=FieldNote)
def edit_field_note(
    note_id: UUID, body: FieldNoteUpdate, conn: Database,
    actor: Annotated[Actor, Depends(require("head", "ops"))],
):
    with conn.begin():
        note = update_field_note(conn, note_id, body.message)
        if note is None:
            raise HTTPException(status_code=404, detail="수정할 현장 메모를 찾을 수 없습니다.")
        return note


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
    background: BackgroundTasks,
    author_id: Annotated[str, Depends(get_field_note_author)],
):
    # C: 현장 메모에 견적·소개서·미팅 요청이 있으면 바로 인계 (FR-127·136)
    background.add_task(auto_handoff, request.app.state.db_engine, event_id)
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
