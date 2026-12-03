"""승인 흐름 API (C 파트, FR-109~120)."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.orm import get_db
from app.modules.communications.models import Draft
from app.modules.participants.b_view import VIEW, ParticipantView
from app.security.roles import Actor, require
from app.workflows import approval

router = APIRouter(prefix="/api/approvals", tags=["approvals"])
staff = require(*approval.VIEW_ROLES)
Kind = Literal["thank_you", "custom", "answer", "regular", "newsletter"]


def _fail(e: Exception):
    if isinstance(e, PermissionError):
        raise HTTPException(403, str(e))
    if isinstance(e, LookupError):
        raise HTTPException(404, str(e))
    if isinstance(e, approval.ApprovalError):
        raise HTTPException(409, {"message": str(e), "problems": e.problems})
    raise e


# ---------------------------------------------------------------- 요청 · 목록 · 기록
class RequestIn(BaseModel):
    draft_ids: list[int] = Field(min_length=1, max_length=500)


@router.post("/requests")
def request_approval(body: RequestIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                     actor: Actor = Depends(require(*approval.REQUEST_ROLES))):
    """FR-109 승인 요청. 준비 완료 초안만 '승인 대기'가 되고, 나머지는 이유와 함께 건너뛴다."""
    return approval.request_many(db, src, body.draft_ids, actor.name, actor.role)


@router.get("")
def approval_queue(kind: Optional[Kind] = None, event_id: Optional[str] = None, db: Session = Depends(get_db),
                   src: ParticipantView = Depends(VIEW), _: Actor = Depends(staff)):
    """FR-110 승인 대기 목록: 종류별 개수, 행사·종류별 묶음, 한 통씩 확인할 메일, 지연 표시."""
    return approval.queue(db, src, kind, event_id)


@router.get("/logs")
def approval_logs(limit: int = 30, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                  _: Actor = Depends(staff)):
    """H-08 ④ 최근 승인 이력 (FR-120)."""
    return approval.recent_logs(db, src, limit)


@router.get("/permissions")
def my_permissions(db: Session = Depends(get_db), actor: Actor = Depends(staff)):
    """지금 사용자가 종류별로 승인할 수 있는지 (본부장 / 맡긴 동안의 매니저). 화면 버튼용."""
    return approval.permissions(db, actor.name, actor.role)


@router.get("/{draft_id}/history")
def approval_history(draft_id: int, db: Session = Depends(get_db), _: Actor = Depends(staff)):
    """FR-120 승인 기록 (고칠 수 없는 기록)."""
    if db.get(Draft, draft_id) is None:
        raise HTTPException(404, "초안이 없습니다")
    return approval.history(db, draft_id)


# ---------------------------------------------------------------- 승인 (FR-111~116)
class ApproveIn(BaseModel):
    draft_ids: list[int] = Field(min_length=1, max_length=500)


@router.post("/approve")
def approve(body: ApproveIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
            actor: Actor = Depends(staff)):
    """체크한 메일 승인 (한 통 또는 여러 통). 하나라도 안 되면 전부 취소. 한 통씩 메일은 혼자만 승인."""
    try:
        return approval.approve(db, src, body.draft_ids, actor.name, actor.role)
    except (PermissionError, approval.ApprovalError) as e:
        _fail(e)


class GroupIn(BaseModel):
    event_id: Optional[str] = None
    kind: Kind
    exclude_draft_ids: list[int] = []
    dry_run: bool = False


@router.post("/approve-group")
def approve_group(body: GroupIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                  actor: Actor = Depends(staff)):
    """FR-111 감사 메일 행사 공통 승인 · FR-112 행사별 묶음 승인. dry_run=true 면 확인 창 내용만."""
    try:
        return approval.approve_group(db, src, body.event_id, body.kind, actor.name, actor.role,
                                      body.exclude_draft_ids, body.dry_run)
    except (PermissionError, approval.ApprovalError) as e:
        _fail(e)


class IdsIn(BaseModel):
    draft_ids: list[int] = Field(min_length=1)


@router.post("/exclude-unsendable")
def exclude_unsendable(body: IdsIn, db: Session = Depends(get_db), actor: Actor = Depends(staff)):
    """'보낼 수 없음'(이미 보낸 행사의 감사 메일 · 행사 후 7일 지난 맞춤·답변)을 한 번에 발송 제외로 정리."""
    try:
        return approval.exclude_unsendable(db, body.draft_ids, actor.name, actor.role)
    except (PermissionError, approval.ApprovalError) as e:
        _fail(e)


class ReasonIn(BaseModel):
    reason: str = ""


@router.post("/{draft_id}/reject")
def reject(draft_id: int, body: ReasonIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
           actor: Actor = Depends(staff)):
    """FR-117 반려 (이유 필수, 한 통씩). 고친 뒤 다시 요청하면 승인 대기로 돌아온다 (FR-118)."""
    try:
        return approval.reject(db, src, draft_id, body.reason, actor.name, actor.role)
    except (PermissionError, approval.ApprovalError) as e:
        _fail(e)


@router.post("/{draft_id}/cancel")
def cancel(draft_id: int, body: ReasonIn, db: Session = Depends(get_db), actor: Actor = Depends(require("head"))):
    """FR-116 본부장이 '보냄' 전 승인을 취소 → 승인 대기로."""
    try:
        return approval.cancel_approval(db, draft_id, body.reason, actor.name, actor.role)
    except (PermissionError, approval.ApprovalError) as e:
        _fail(e)


# ---------------------------------------------------------------- 승인 맡기기 (FR-115·116)
class DelegationIn(BaseModel):
    kinds: list[Kind] = Field(min_length=1)
    start_date: date
    end_date: date
    include_individual: bool = False
    delegate: Optional[str] = None


@router.get("/delegations")
def delegations(db: Session = Depends(get_db), _: Actor = Depends(staff)):
    """맡긴 기록 (지금 유효한지 active 로 표시). 매니저 화면의 '대리 승인 가능' 배너에 쓴다."""
    return approval.list_delegations(db)


@router.get("/delegates")
def delegates(db: Session = Depends(get_db), _: Actor = Depends(require("head"))):
    """승인을 맡길 수 있는 운영 매니저 목록 (맡길 사람 고르기)."""
    return approval.ops_managers(db)


@router.post("/delegations", status_code=201)
def create_delegation(body: DelegationIn, db: Session = Depends(get_db), actor: Actor = Depends(require("head"))):
    try:
        return approval.create_delegation(db, actor=actor.name, role=actor.role, **body.model_dump())
    except (PermissionError, approval.ApprovalError) as e:
        _fail(e)


@router.post("/delegations/{delegation_id}/cancel")
def cancel_delegation(delegation_id: int, db: Session = Depends(get_db), actor: Actor = Depends(require("head"))):
    try:
        return approval.cancel_delegation(db, delegation_id, actor=actor.name, role=actor.role)
    except (PermissionError, LookupError) as e:
        _fail(e)
