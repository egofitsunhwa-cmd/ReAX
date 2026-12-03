"""메일 초안 · 답변 모음 · 정책 검사 API."""
from __future__ import annotations

import app.core.config  # noqa: F401  (저장소 최상위를 sys.path 에 추가해 ai 패키지를 불러옴)

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.validators.writing_policy import check
from app.db.orm import get_db
from app.core.config import as_of
from app.modules.communications import batch, schedule, service, thank_you
from app.modules.communications.models import AnswerEntry, Draft, DraftRevision
from app.modules.participants.b_view import VIEW, ParticipantView
from app.security.roles import Actor, get_actor, require
from app.workflows.screen_text import clean_all  # 화면에 요구사항 번호를 내보내지 않음 — C 한지원 (김선화 확인 필요)

router = APIRouter(prefix="/api", tags=["communications"])
staff = require("head", "ops")


def _draft(d: Draft) -> dict:
    return {"id": d.id, "kind": d.kind, "participant_id": d.participant_id, "event_id": d.event_id,
            "issue_date": d.issue_date.isoformat() if d.issue_date else None, "subject": d.subject, "body": d.body,
            "status": d.status, "reasons": clean_all(d.reasons), "article_ids": d.article_ids,
            "personalization": d.personalization, "policy": d.policy, "version": d.version, "edited_by": d.edited_by,
            "scheduled_send_at": d.scheduled_send_at.isoformat() if d.scheduled_send_at else None,
            "deadline_at": d.deadline_at.isoformat() if d.deadline_at else None,
            "sent_at": d.sent_at.isoformat() if d.sent_at else None,
            "approved_by": d.approved_by, "approved_at": d.approved_at.isoformat() if d.approved_at else None,
            "delay_reason": thank_you.delay_reason(d, as_of()),          # 승인 지연 / 발송 지연 (FR-063)
            "overdue": thank_you.delay_reason(d, as_of()) is not None,
            "overdue_days": schedule.overdue_days(d.scheduled_send_at, as_of()) if thank_you.delay_reason(d, as_of()) else 0}


class GenerateIn(BaseModel):
    kind: Literal["thank_you", "custom", "regular", "newsletter"]
    event_id: Optional[str] = None
    issue_date: Optional[date] = None


@router.post("/drafts/generate")
def generate(body: GenerateIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
             actor: Actor = Depends(staff)):
    """FR-057 감사 메일 · FR-064 맞춤 연락(미동의 질문자는 답변 메일 kind=answer 로 함께 생성) · FR-076 정기 콘텐츠 · 뉴스레터 초안 생성."""
    try:
        if body.kind == "regular":
            if not body.issue_date:
                raise ValueError("정기 콘텐츠는 issue_date(월요일)가 필요합니다")
            return dict(service.generate_regular(db, src, body.issue_date, actor.name))
        if body.kind == "newsletter":
            if not body.issue_date:
                raise ValueError("뉴스레터는 issue_date(첫째 월요일)가 필요합니다")
            return dict(service.generate_newsletter(db, src, body.issue_date, actor.name))
        if not body.event_id:
            raise ValueError("감사·맞춤 초안은 event_id가 필요합니다")
        fn = service.generate_thank_you if body.kind == "thank_you" else service.generate_custom
        return dict(fn(db, src, body.event_id, actor.name))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/drafts")
def list_drafts(kind: Optional[str] = None, event_id: Optional[str] = None, status: Optional[str] = None,
                issue_date: Optional[date] = None, participant_id: Optional[str] = None,
                overdue: Optional[bool] = None, db: Session = Depends(get_db), _: Actor = Depends(staff)):
    stmt = select(Draft)
    for col, val in ((Draft.kind, kind), (Draft.event_id, event_id), (Draft.status, status),
                     (Draft.issue_date, issue_date), (Draft.participant_id, participant_id)):
        if val is not None:
            stmt = stmt.where(col == val)
    rows = [{**_draft(d), "sales_hold": batch.held(db, d)} for d in db.scalars(stmt.order_by(Draft.id))]
    return [x for x in rows if x["overdue"] == overdue] if overdue is not None else rows       # FR-063 일정 초과 필터


def _get(db: Session, draft_id: int) -> Draft:
    d = db.get(Draft, draft_id)
    if not d:
        raise HTTPException(404, "초안이 없습니다")
    return d


@router.get("/drafts/{draft_id}")
def get_draft(draft_id: int, db: Session = Depends(get_db), _: Actor = Depends(staff)):
    d = _get(db, draft_id)
    return {**_draft(d), "sales_hold": batch.held(db, d)}


@router.get("/drafts/{draft_id}/preview")
def preview(draft_id: int, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
            _: Actor = Depends(staff)):
    """FR-098 미리보기 (수신자·제목·본문·링크·발신 명의)."""
    return service.preview(db, src, _get(db, draft_id))


class EditIn(BaseModel):
    subject: Optional[str] = None
    body: Optional[str] = None


@router.patch("/drafts/{draft_id}")
def edit(draft_id: int, body: EditIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
         actor: Actor = Depends(staff)):
    """FR-096 초안 수정 → 정책 재검사."""
    try:
        return _draft(service.edit(db, src, _get(db, draft_id), body.subject, body.body, actor.name))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/drafts/{draft_id}/regenerate")
def regenerate(draft_id: int, polish: bool = False, db: Session = Depends(get_db),
               src: ParticipantView = Depends(VIEW), actor: Actor = Depends(staff)):
    """FR-097 재생성 (polish=true 이면 LLM으로 문장 다듬기, 실패·위반 시 원문 유지)."""
    try:
        return _draft(service.regenerate(db, src, _get(db, draft_id), actor.name, polish))
    except ValueError as e:
        raise HTTPException(409, str(e))


@router.get("/drafts/{draft_id}/revisions")
def revisions(draft_id: int, db: Session = Depends(get_db), _: Actor = Depends(staff)):
    """FR-193 수정 이력."""
    _get(db, draft_id)
    return [{"version": r.version, "action": r.action, "editor": r.editor, "subject": r.subject, "body": r.body,
             "created_at": r.created_at.isoformat()}
            for r in db.scalars(select(DraftRevision).where(DraftRevision.draft_id == draft_id)
                                .order_by(DraftRevision.version))]


class PolicyIn(BaseModel):
    subject: str
    body: str
    kind: Literal["thank_you", "custom", "regular", "other"] = "other"
    marketing_consent: Optional[bool] = True


@router.post("/policy/check")
def policy_check(body: PolicyIn, src: ParticipantView = Depends(VIEW), _: Actor = Depends(get_actor)):
    """FR-095 글쓰기·수신 동의 정책 검사 (임의 문안)."""
    return check(body.subject, body.body, kind=body.kind, marketing_consent=body.marketing_consent,
                 other_companies=src.companies()).to_dict()


# ---------------------------------------------------------------- 답변 모음
def _ans(a: AnswerEntry) -> dict:
    return {"id": a.id, "question": a.question, "answer_text": a.answer_text, "topic": a.topic,
            "article_id": a.article_id, "field_answer_by": a.field_answer_by, "event_id": a.event_id,
            "author": a.author, "author_role": a.author_role, "status": a.status, "approved_by": a.approved_by}


class AnswerIn(BaseModel):
    question: str
    answer_text: str
    topic: Optional[str] = None
    article_id: Optional[str] = None
    field_answer_by: Optional[str] = None
    event_id: Optional[str] = None


@router.get("/answers")
def list_answers(status: Optional[str] = None, db: Session = Depends(get_db), _: Actor = Depends(get_actor)):
    stmt = select(AnswerEntry)
    if status:
        stmt = stmt.where(AnswerEntry.status == status)
    return [_ans(a) for a in db.scalars(stmt.order_by(AnswerEntry.id))]


@router.post("/answers", status_code=201)
def create_answer(body: AnswerIn, db: Session = Depends(get_db), actor: Actor = Depends(require("ops", "sales", "head"))):
    """FR-197 운영 매니저·영업팀장이 답변 작성 (FR-196 현장 답변자 기록)."""
    try:
        return _ans(service.create_answer(db, author=actor.name, author_role=actor.role, **body.model_dump()))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/answers/{answer_id}/approve")
def approve(answer_id: int, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
            actor: Actor = Depends(require("head"))):
    """FR-197 본부장 승인 → FR-195 같은 질문 초안에 재사용."""
    a = db.get(AnswerEntry, answer_id)
    if not a:
        raise HTTPException(404, "답변이 없습니다")
    return service.approve_answer(db, src, a, actor.name)


# ---------------------------------------------------------------- 감사 메일 운영 (FR-059~063)
class MaterialsIn(BaseModel):
    approved: bool
    note: Optional[str] = None


@router.get("/thank-you/summary")
def thank_you_summary(db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW), _: Actor = Depends(staff)):
    """대시보드: 행사별 감사 메일 건수(대상·발송·미발송·지연·누락)와 전체 발송률·미발송률(후속 연락 완료율)."""
    return thank_you.send_summary(db, src)


@router.get("/thank-you/monitor")
def thank_you_monitor(event_id: Optional[str] = None, only_issues: bool = False, db: Session = Depends(get_db),
                      src: ParticipantView = Depends(VIEW), _: Actor = Depends(staff)):
    """FR-062 미발송·누락 행사 탐지, FR-063 발송 예정 시점 초과 표시. 문제가 있는 행사만 보려면 only_issues=true."""
    return thank_you.monitor(db, src, event_id, only_issues)


@router.get("/thank-you/{event_id}/materials-approval")
def get_materials_approval(event_id: str, db: Session = Depends(get_db), _: Actor = Depends(staff)):
    return thank_you.get_materials_approval(db, event_id)


@router.put("/thank-you/{event_id}/materials-approval")
def put_materials_approval(event_id: str, body: MaterialsIn, db: Session = Depends(get_db),
                           src: ParticipantView = Depends(VIEW), actor: Actor = Depends(staff)):
    """FR-060 강사의 발표 자료 공유 승인 기록. 승인하면 이미 만든 감사 메일 초안에 자료 링크가 들어간다."""
    try:
        return thank_you.set_materials_approval(db, src, event_id, body.approved, actor.name, body.note)
    except LookupError as e:
        raise HTTPException(404, str(e))


class SelectIn(BaseModel):
    draft_ids: Optional[list[int]] = None      # 주면 선택한 초안만 (일괄 선택), 없으면 행사 전체


class AutoSendIn(BaseModel):
    enabled: bool


@router.post("/thank-you/{event_id}/approve")
def thank_you_approve(event_id: str, body: Optional[SelectIn] = None, db: Session = Depends(get_db),
                      src: ParticipantView = Depends(VIEW), actor: Actor = Depends(require("head"))):
    """행사의 감사 메일 문안을 한 번에 승인 (정책 §3.1). draft_ids 로 선택한 초안만 승인할 수도 있다.
    대표·임원 등은 제외되어 한 통씩 승인해야 한다 (§6)."""
    try:
        return thank_you.approve_event(db, src, event_id, actor.name, body.draft_ids if body else None)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.post("/drafts/{draft_id}/approve")
def approve_one(draft_id: int, db: Session = Depends(get_db), actor: Actor = Depends(require("head"))):
    """한 통씩 승인 (대표·임원, 연락 요청자, 검사 경고 메일). 준비 완료 초안만 가능."""
    try:
        return _draft(thank_you.approve_draft(db, _get(db, draft_id), actor.name))
    except ValueError as e:
        raise HTTPException(409, str(e))


@router.post("/thank-you/{event_id}/virtual-send")
def thank_you_virtual_send(event_id: str, body: Optional[SelectIn] = None, db: Session = Depends(get_db),
                           src: ParticipantView = Depends(VIEW), actor: Actor = Depends(require("head"))):
    """가상 발송(NFR-013): **승인된** 초안 중 예정 시각이 지난 것에 발송 처리 시각만 기록한다. 실제 메일은 보내지 않는다.
    draft_ids 로 선택한 초안만 보낼 수도 있다 (일괄 선택 발송)."""
    if event_id not in src.events:
        raise HTTPException(404, f"등록되지 않은 행사입니다: {event_id}")
    return thank_you.virtual_send(db, src, event_id, actor.name, body.draft_ids if body else None)


@router.get("/thank-you/{event_id}/auto-send")
def get_auto_send(event_id: str, db: Session = Depends(get_db), _: Actor = Depends(staff)):
    """예약 자동 발송 설정과 마지막 실행 결과."""
    return thank_you.get_auto_send(db, event_id)


@router.put("/thank-you/{event_id}/auto-send")
def put_auto_send(event_id: str, body: AutoSendIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                  actor: Actor = Depends(require("head"))):
    """예약 자동 발송 켜기·끄기(본부장). 켜져 있으면 서버가 정기적으로 승인된 초안 중 예정 시각이 지난 것을 가상 발송한다.
    승인되지 않은 초안은 나가지 않는다 (정책 §1)."""
    try:
        return thank_you.set_auto_send(db, src, event_id, body.enabled, actor.name)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.post("/thank-you/auto-send/run")
def run_auto_send(db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW), _: Actor = Depends(require("head"))):
    """자동 발송 점검을 지금 한 번 실행 (스케줄러가 하는 일과 같다). 시연·확인용."""
    return thank_you.run_auto_send(db, src)


# ---------------------------------------------------------------- 맞춤 연락·답변 메일·정기 콘텐츠·뉴스레터 운영
class BatchIn(BaseModel):
    kind: Literal["custom", "answer", "regular", "newsletter"]
    event_id: Optional[str] = None             # 맞춤 연락·답변 메일: 행사
    issue_date: Optional[date] = None          # 정기 콘텐츠·뉴스레터: 회차(월요일)
    draft_ids: Optional[list[int]] = None      # 주면 선택한 초안만


def _batch(fn, body: BatchIn, db, src, actor: Actor):
    try:
        return fn(db, src, body.kind, actor.name, event_id=body.event_id, issue_date=body.issue_date,
                  draft_ids=body.draft_ids)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except KeyError:
        raise HTTPException(404, "등록되지 않은 행사입니다")


@router.post("/drafts/approve-batch")
def approve_batch(body: BatchIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                  actor: Actor = Depends(require("head"))):
    """맞춤 연락·답변 메일은 행사마다, 정기 콘텐츠·뉴스레터는 회차마다 문안을 한 번에 승인 (정책 §6). 대표·임원 등은 한 통씩."""
    return _batch(batch.approve_batch, body, db, src, actor)


@router.post("/drafts/virtual-send-batch")
def virtual_send_batch(body: BatchIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                       actor: Actor = Depends(require("head"))):
    """승인된 초안 중 예정 시각이 된 것만 가상 발송. 행사 후 7일이 지난 맞춤 연락은 보내지 않는다 (FR-070)."""
    return _batch(batch.virtual_send_batch, body, db, src, actor)


@router.get("/drafts/batch/status")
def batch_status(kind: Literal["custom", "answer", "regular", "newsletter"], event_id: Optional[str] = None,
                 issue_date: Optional[date] = None, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                 _: Actor = Depends(staff)):
    """행사·회차 단위 승인·발송 현황, 예정 시각, 기한(7일), 승인 알림 대상 여부."""
    try:
        return batch.status(db, src, kind, event_id=event_id, issue_date=issue_date)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except KeyError:
        raise HTTPException(404, "등록되지 않은 행사입니다")


@router.get("/participants/{participant_id}/contact-history")
def contact_history(participant_id: str, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                    _: Actor = Depends(staff)):
    """FR-075 연락 이력 확인: 보낸·준비한 메일, 남긴 질문과 답변, 과거 연락, 반복 연락 제한 여부."""
    try:
        return service.contact_history(db, src, participant_id)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.get("/participants/{participant_id}/deliveries")
def participant_deliveries(participant_id: str, db: Session = Depends(get_db), _: Actor = Depends(staff)):
    """FR-085 참가자에게 전달한(또는 전달 예정인) 글 목록. sent=true 는 가상 발송까지 끝난 것."""
    return service.deliveries(db, participant_id=participant_id)


@router.get("/content/articles/{article_id}/deliveries")
def article_deliveries(article_id: str, db: Session = Depends(get_db), _: Actor = Depends(staff)):
    """FR-085 한 글이 누구에게 전달됐는지(참가자 아이디 기준, 이메일은 내보내지 않음)."""
    return service.deliveries(db, article_id=article_id)
