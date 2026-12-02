"""다른 사람 코드가 갈아 끼워 쓸 수 있는 연결 지점 (FR-099·101·106·108).

이 브랜치는 남의 파일(communications/*, ai/agents/draft_writer.py)을 고치지 않는다.
대신 그 코드의 함수와 **같은 모양**의 함수를 여기에 두어, 코드 주인이 원하면 한 줄로 바꿔 끼울 수 있게 한다.
바꿔 끼우지 않으면 지금 동작은 그대로다.

연결 예 (코드 주인이 할 일, 합칠 때 팀과 이야기):
  communications/batch.py      _recheck(db, src, d) -> bool
      → from app.modules.consent.hooks import recheck_ok as _recheck
        막힌 이유 문장이 필요하면 recheck_reason(db, src, d) 를 쓴다 (FR-108, 사유는 FR-106 공통 이름)
  communications/service.py    미동의자 질문 답변을 만들기 전에
      → if ctx.pre_event_question and answer_enabled(db): ...   (연락 기준 '미동의자 질문 답변', FR-101·105)
  communications/thank_you.py  monitor 의 누락 계산
      → missing = sorted(attendees - live_ids - excluded_participants(db, ev_id))   (FR-106 ④)
  ai/agents/draft_writer.py    excluded 사유 문장
      → reason_text(kind, attended, consent, has_question) 로 공통 이름을 얻는다 (FR-106 ①)
  영업 인계 · 승인 코드            임원 직함·인계 기한
      → criteria.get_value(db, "exec_titles"), criteria.get_value(db, "handoff_due_days")
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.communications import service
from app.modules.communications.models import Draft
from app.modules.consent import criteria, reasons as R, rules
from app.modules.consent.rules import Person
from app.modules.participants.b_view import ParticipantView


def recheck_reason(db: Session, src: ParticipantView, d: Draft) -> Optional[str]:
    """보내기 직전·승인할 때 다시 보기 (FR-099·108). 지금 값으로도 이 종류의 메일이 허용되면 None,
    막히면 FR-106 공통 사유 이름이 든 한 줄. 판단은 consent.rules 표와 같다. 읽기만 하고 아무것도 바꾸지 않는다."""
    if d.kind in ("custom", "answer", "thank_you"):
        ctx = src.get(d.participant_id, d.event_id) if d.participant_id and d.event_id else None
        if ctx is None:
            return R.label(R.BAD_CONTACT, "참가 기록을 찾을 수 없음")
        if ctx.email != d.recipient_email:
            return R.label(R.BAD_CONTACT, "이메일이 바뀜")
        who = Person(ctx.attended, ctx.marketing_consent, ctx.email, bool(ctx.pre_event_question))
    else:
        emails = {c.email.strip().lower() for c in src.consented_people()} | set(service._subscribers(src))
        who = Person(None, d.recipient_email.strip().lower() in emails, d.recipient_email)
    res = rules.recheck(d.kind, who)
    if res.allowed:
        return None
    return res.text or f"{res.note} → 종류가 달라짐"


def recheck_ok(db: Session, src: ParticipantView, d: Draft) -> bool:
    """batch._recheck 와 같은 모양 (True = 보내도 됨). 그대로 바꿔 끼울 수 있다."""
    return recheck_reason(db, src, d) is None


def answer_enabled(db: Session) -> bool:
    """연락 기준 '미동의자 질문 답변' 스위치 (FR-101·199). 처음 값은 켜짐."""
    return bool(criteria.get_value(db, "decliner_answer"))


def excluded_participants(db: Session, event_id: str, kind: str = "thank_you") -> set:
    """사유가 남아 제외된 사람 (FR-106 ④). 누락 알림에서 빼는 데 쓴다."""
    return set(db.scalars(select(Draft.participant_id).where(Draft.kind == kind, Draft.event_id == event_id,
                                                             Draft.status == "excluded")))


def reason_text(kind: str, attended: Optional[bool], consent: Optional[bool], email: Optional[str],
                has_question: bool = False) -> Optional[str]:
    """초안을 만들지 않는 이유를 FR-106 공통 이름으로 (허용이면 None)."""
    d = rules.decide(kind, Person(attended, consent, email, has_question))
    return None if d.allowed else (d.text or d.note)
