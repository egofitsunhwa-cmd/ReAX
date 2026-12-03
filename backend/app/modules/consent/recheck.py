"""정보가 바뀐 뒤 자동 재검사 (FR-106 ③).

고객의 이메일·동의·참석이 고쳐지거나 명단·사후 설문을 다시 올리면, 손으로 넣지 않아도 사유가 풀린 사람의 초안이 만들어진다.
- 초안 만들기는 사람 단위로 안전하다: 이미 보낸 초안은 건드리지 않고, 담당자가 고친 초안은 덮어쓰지 않고,
  내용이 같으면 그대로 둔다. 그래서 행사 전체를 다시 돌려도 '새로 풀린 사람'만 새 초안이 생긴다.
- 다른 사람의 메일이 이미 나갔어도 그 사람 것만 따로 만든다 (감사 메일 포함).
- 맞춤·답변은 최대 기한(행사 후 7일)이 지났으면 만들지 않고 '기한 지남'으로 남긴다.
새로 생긴 초안은 승인 큐의 "새로 추가"로 보인다 (이 모듈이 돌려주는 new_drafts).
"""
from __future__ import annotations

import app.core.config  # noqa: F401

import logging
import os
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.modules.communications import schedule, service
from app.modules.communications.models import Draft
from app.modules.consent import reasons as R
from app.modules.participants.b_view import ParticipantView
from app.workflows.screen_text import clean_all

log = logging.getLogger(__name__)
KINDS = ("thank_you", "custom", "answer")


def recheck_event(db: Session, src: ParticipantView, event_id: str, actor: str = "자동 재검사") -> dict:
    row = src.events.get(event_id)
    if row is None:
        raise LookupError(f"등록되지 않은 행사입니다: {event_id}")
    before = set(db.scalars(select(Draft.id).where(Draft.event_id == event_id, Draft.kind.in_(KINDS))))
    stats = {}
    if schedule.event_ended(row.event_date, row.ended_at, as_of()):      # 감사 메일은 행사가 끝난 뒤에만 (FR-057)
        stats["thank_you"] = dict(service.generate_thank_you(db, src, event_id, actor))
    stats["custom"] = dict(service.generate_custom(db, src, event_id, actor))
    fresh = [d for d in db.scalars(select(Draft).where(Draft.event_id == event_id, Draft.kind.in_(KINDS)).order_by(Draft.id))
             if d.id not in before]
    now = schedule.now()
    for d in fresh:                                                      # 맞춤·답변은 기한이 지나면 새로 만들지 않는다 (FR-070)
        if d.kind in ("custom", "answer") and d.deadline_at and now > d.deadline_at and not d.sent_at:
            d.status = "excluded"
            d.reasons = [*(d.reasons or []), R.label(R.PAST_DEADLINE, "행사 후 7일이 지나 새로 만들지 않음")]
            d.approved_by = d.approved_at = None
    db.commit()
    return {"event_id": event_id, "stats": stats,
            "new_drafts": [{"id": d.id, "kind": d.kind, "status": d.status, "participant_id": d.participant_id,
                            "event_id": d.event_id, "reasons": clean_all(d.reasons)} for d in fresh]}


def recheck_participant(db: Session, src: ParticipantView, participant_id: str, actor: str = "자동 재검사") -> dict:
    """고객 한 명의 이메일·동의·참석을 고친 뒤 부른다 (FR-106 ③). 그 사람이 들어 있는 행사를 다시 검사하므로
    사유가 풀린 그 사람의 초안만 새로 생기고 나머지는 그대로다."""
    events = sorted({r.event_id for r in src.rows if r.participant_id == str(participant_id)})
    if not events:
        raise LookupError("참가자를 찾을 수 없습니다")
    results = [recheck_event(db, src, ev, actor) for ev in events]
    return {"participant_id": str(participant_id), "events": events,
            "new_drafts": [d for r in results for d in r["new_drafts"] if d["participant_id"] == str(participant_id)]}


def recheck_all(db: Session, src: ParticipantView, actor: str = "자동 재검사") -> list:
    return [recheck_event(db, src, ev, actor) for ev in sorted(src.events)]


def auto_recheck(engine, event_id: Optional[str] = None) -> None:
    """명단·설문 업로드 뒤 백그라운드에서 호출. 실패해도 업로드 결과에는 영향이 없다 (개인정보는 로그에 남기지 않음).
    REAX_AUTO_RECHECK=0 이면 하지 않는다."""
    if os.getenv("REAX_AUTO_RECHECK", "1") == "0":
        return
    try:
        with Session(engine) as db:
            src = ParticipantView(db.connection())
            if event_id:
                recheck_event(db, src, event_id)
            else:
                recheck_all(db, src)
    except Exception as e:  # noqa: BLE001
        log.warning("발송 대상 자동 재검사 실패: %s", type(e).__name__)
