"""답변 메일의 답 담당 지정 (FR-199). 답이 필요한 답변 메일을 모아 보고, 본부장이 담당을 정한다.

- 기본: 운영 매니저가 먼저 쓴다 (지정이 없으면 담당은 ops).
- 매니저가 못 쓰면 본부장이 운영 매니저·영업팀장 중에서 담당을 지정한다 (영업팀장은 답 작성 권한이 있다, FR-195).
- 쓴 답은 답변 모음(AnswerEntry)에 저장돼 같은 질문에 다시 쓰인다 — 그 부분은 기존 답변 모음 기능이 한다.
- 지정이 끝났는지는 초안 상태로 본다: 더 이상 '답변 필요'가 아니면 끝.
"""
from __future__ import annotations

import app.core.config  # noqa: F401

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.communications.models import Draft
from app.modules.consent.models import AnswerAssignment
from app.modules.participants.b_view import ParticipantView

ROLES = ("ops", "sales")
DEFAULT_ROLE = "ops"


class AssignmentError(ValueError):
    """지정할 수 없는 초안이거나 값이 틀림 (409/422)."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _row(d: Draft, a: Optional[AnswerAssignment], src: ParticipantView, full: bool) -> dict:
    ctx = src.get(d.participant_id, d.event_id) if d.participant_id and d.event_id else None
    out = {"draft_id": d.id, "event_id": d.event_id, "event_name": ctx.event_name if ctx else None,
           "question": ctx.pre_event_question if ctx else None, "status": d.status,
           "assigned": a is not None, "assignee_role": a.assignee_role if a else DEFAULT_ROLE,
           "assignee_name": a.assignee_name if a else None, "note": a.note if a else None,
           "assigned_by": a.assigned_by if a else None, "assigned_at": a.assigned_at.isoformat() if a else None,
           "state": "open" if d.status == "needs_answer" else "done"}
    if full:                                              # 영업팀장에게는 질문만 보이고 누구인지는 가린다
        out |= {"participant_id": d.participant_id, "name": ctx.name if ctx else None,
                "company": ctx.company if ctx else None}
    return out


def needed(db: Session, src: ParticipantView, *, role: str, event_id: Optional[str] = None,
           only_mine: bool = False) -> list:
    """'답변 필요'인 답변 메일. only_mine 이면 내 역할이 담당인 것만 (영업팀장은 항상 지정받은 것만)."""
    stmt = select(Draft).where(Draft.kind == "answer", Draft.status == "needs_answer", Draft.sent_at.is_(None))
    if event_id:
        stmt = stmt.where(Draft.event_id == event_id)
    out = []
    for d in db.scalars(stmt.order_by(Draft.id)):
        row = _row(d, db.get(AnswerAssignment, d.id), src, full=role != "sales")
        if (only_mine or role == "sales") and row["assignee_role"] != role:
            continue
        out.append(row)
    return out


def assign(db: Session, src: ParticipantView, draft_id: int, assignee_role: str, assignee_name: Optional[str],
           note: Optional[str], actor: str) -> dict:
    if assignee_role not in ROLES:
        raise AssignmentError("담당은 운영 매니저(ops) 또는 영업팀장(sales)이어야 합니다")
    d = db.get(Draft, draft_id)
    if d is None:
        raise LookupError("초안을 찾을 수 없습니다")
    if d.kind != "answer" or d.status != "needs_answer" or d.sent_at:
        raise AssignmentError("'답변 필요' 상태의 답변 메일만 담당을 지정할 수 있습니다", 409)
    name = (assignee_name or "").strip() or None
    if name and len(name) > 64:
        raise AssignmentError("담당자 이름은 64자 이하여야 합니다")
    memo = (note or "").strip() or None
    a = db.get(AnswerAssignment, draft_id)
    if a is None:
        a = AnswerAssignment(draft_id=draft_id, assignee_role=assignee_role, assignee_name=name, note=memo,
                             assigned_by=actor)
        db.add(a)
    else:                                                  # 다시 지정하면 담당을 바꾼다
        a.assignee_role, a.assignee_name, a.note, a.assigned_by = assignee_role, name, memo, actor
    db.commit()
    return _row(d, a, src, full=True)


def unassign(db: Session, draft_id: int) -> None:
    """지정을 풀면 다시 기본(운영 매니저)이 담당이다."""
    a = db.get(AnswerAssignment, draft_id)
    if a is None:
        raise LookupError("지정된 담당이 없습니다")
    db.delete(a)
    db.commit()
