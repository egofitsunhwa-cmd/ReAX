"""연락 기준 · 수신 동의 규칙 API (FR-099·105).

본부장(head)만 바꾼다. 운영 매니저(ops)는 보기 + 변경 요청. 영업팀(sales)에게는 보이지 않는다 (권한정책 v0.9).
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.orm import get_db
from datetime import date

from app.modules.consent import answers, criteria, exclusions as excl, recheck, rules
from app.modules.participants.b_view import VIEW, ParticipantView
from app.security.roles import Actor, get_actor, require

router = APIRouter(prefix="/api/contact-criteria", tags=["consent"])
recheck_router = APIRouter(prefix="/api/consent", tags=["consent"])
viewer = require("head", "ops")
editor = require("head")


class ChangeIn(BaseModel):
    value: Any
    reason: Optional[str] = None


class ReasonIn(BaseModel):
    reason: Optional[str] = None


class DecideIn(BaseModel):
    note: Optional[str] = None   # 반려할 때는 반려 이유(필수)


def _guard(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except criteria.CriteriaError as e:
        raise HTTPException(422, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.get("")
def get_criteria(db: Session = Depends(get_db), actor: Actor = Depends(viewer)):
    """FR-105 연락 기준 한 화면. can_edit 는 본부장만 true, 매니저는 can_request."""
    return {**criteria.describe(db), "can_edit": actor.role == "head", "can_request": actor.role == "ops",
            "pending_requests": criteria.list_requests(db, "pending")["pending_count"] if actor.role == "head" else None}


@router.get("/rules")
def get_rules(_: Actor = Depends(viewer)):
    """FR-099·106 메일 종류별 허용 규칙과 종류별 제외 사유 (O-11 ④ 수신 동의 정책)."""
    return {"rules": rules.rule_table()}


@router.get("/history")
def get_history(key: Optional[str] = None, db: Session = Depends(get_db), _: Actor = Depends(viewer)):
    return criteria.history(db, key)


@router.get("/change-requests")
def get_requests(status: Optional[str] = None, mine: bool = False, db: Session = Depends(get_db),
                 actor: Actor = Depends(viewer)):
    """mine=true: 내가 보낸 요청만 (매니저 화면의 '내 변경 요청' — 대기·적용·반려와 그 이유)."""
    return criteria.list_requests(db, status, requested_by=actor.name if mine else None)


@router.post("/change-requests/{request_id}/apply")
def apply_request(request_id: int, body: DecideIn = DecideIn(), db: Session = Depends(get_db),
                  actor: Actor = Depends(editor)):
    return _guard(criteria.decide_request, db, request_id, True, actor.name, actor.role, body.note)


@router.post("/change-requests/{request_id}/reject")
def reject_request(request_id: int, body: DecideIn = DecideIn(), db: Session = Depends(get_db),
                   actor: Actor = Depends(editor)):
    return _guard(criteria.decide_request, db, request_id, False, actor.name, actor.role, body.note)


@router.put("/{key}")
def put_value(key: str, body: ChangeIn, db: Session = Depends(get_db), actor: Actor = Depends(editor)):
    """값 바꾸기 (본부장). 이유 필수, 이전 값·새 값·누가·언제를 이력에 남긴다."""
    return _guard(criteria.change, db, key, body.value, body.reason, actor.name, actor.role)


@router.post("/{key}/reset")
def reset_value(key: str, body: ReasonIn, db: Session = Depends(get_db), actor: Actor = Depends(editor)):
    return _guard(criteria.reset, db, key, body.reason, actor.name, actor.role)


@router.post("/{key}/change-requests", status_code=201)
def request_change(key: str, body: ChangeIn, db: Session = Depends(get_db), actor: Actor = Depends(require("ops"))):
    """매니저의 변경 요청. 본부장 화면의 대기 건수(pending_requests)로 알려 준다."""
    r = _guard(criteria.request_change, db, key, body.value, body.reason, actor.name)
    return {"id": r.id, "key": r.key, "status": r.status}


@recheck_router.post("/recheck")
def run_recheck(event_id: Optional[str] = None, participant_id: Optional[str] = None, db: Session = Depends(get_db),
                src: ParticipantView = Depends(VIEW), actor: Actor = Depends(require("head", "ops"))):
    """FR-106 ③ 이메일·동의·참석을 고쳤거나 명단·설문을 다시 올린 뒤의 재검사. 사유가 풀린 사람의 초안만 새로 생기고
    (승인 큐 '새로 추가'), 이미 나간 메일·담당자가 고친 초안은 그대로다. 손으로 사람을 넣는 기능은 없다."""
    try:
        if participant_id:                       # 고객 상세에서 이메일·동의·참석을 고친 직후: 그 사람만 다시 검사
            return recheck.recheck_participant(db, src, participant_id, actor.name)
        if event_id:
            return recheck.recheck_event(db, src, event_id, actor.name)
        return {"events": recheck.recheck_all(db, src, actor.name)}
    except LookupError as e:
        raise HTTPException(404, str(e))


@recheck_router.get("/exclusions")
def get_exclusions(kind: str, event_id: Optional[str] = None, issue_date: Optional[date] = None,
                   db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                   _: Actor = Depends(require("head", "ops"))):
    """FR-106 ② 발송 제외 목록: 그 행사(또는 정기 콘텐츠·뉴스레터 회차)에서 이 종류의 메일을 받지 않는 사람과 사유.
    승인 큐 행사 묶음의 "제외 N명 → 사람별 사유"가 부른다. 사유는 공통 이름이고 종류별로 쓸 수 있는 것만 나온다."""
    try:
        return excl.exclusions(db, src, kind, event_id=event_id, issue_date=issue_date)
    except excl.ExclusionError as e:
        raise HTTPException(422, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))


class AssignIn(BaseModel):
    draft_id: int
    assignee_role: str
    assignee_name: Optional[str] = None
    note: Optional[str] = None


@recheck_router.get("/answer-needed")
def get_answer_needed(event_id: Optional[str] = None, mine: bool = False, db: Session = Depends(get_db),
                      src: ParticipantView = Depends(VIEW), actor: Actor = Depends(get_actor)):
    """FR-199 답이 필요한 답변 메일과 담당. 지정이 없으면 운영 매니저가 먼저 쓴다.
    영업팀장은 자기에게 지정된 것만 보이고, 질문만 보이며 누구인지는 가린다."""
    return answers.needed(db, src, role=actor.role, event_id=event_id, only_mine=mine)


@recheck_router.put("/answer-assignments")
def put_answer_assignment(body: AssignIn, db: Session = Depends(get_db), src: ParticipantView = Depends(VIEW),
                          actor: Actor = Depends(require("head"))):
    """FR-199 매니저가 못 쓰는 답의 담당을 본부장이 지정한다 (운영 매니저·영업팀장). 다시 지정하면 바뀐다."""
    try:
        return answers.assign(db, src, body.draft_id, body.assignee_role, body.assignee_name, body.note, actor.name)
    except answers.AssignmentError as e:
        raise HTTPException(e.status, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))


@recheck_router.delete("/answer-assignments/{draft_id}", status_code=204)
def delete_answer_assignment(draft_id: int, db: Session = Depends(get_db), _: Actor = Depends(require("head"))):
    """지정을 풀면 다시 운영 매니저가 담당이다."""
    try:
        answers.unassign(db, draft_id)
    except LookupError as e:
        raise HTTPException(404, str(e))
