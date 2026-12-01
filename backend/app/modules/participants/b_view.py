"""B 파트 읽기 전용 참가자 조회 (A의 테이블 → B가 쓰는 맥락).

B는 참가자·행사·설문·연락 데이터를 만들거나 고치지 않고 이 클래스로 읽기만 한다.
읽는 테이블: events, participants, event_participations, consent_records, survey_responses,
historical_contacts, field_notes (모두 A의 data-pipeline 이 적재).
요청마다 새로 만들어 A가 갱신한 데이터를 바로 반영한다 (가상데이터 규모에서는 한 번에 읽어도 충분).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Optional

import app.core.config as config  # noqa: F401  (ai 패키지 경로)
from ai.agents.draft_writer import EventInfo, Recipient
from ai.schemas.interest import ParticipantContext, SurveyAnswer
from app.db.schema import (consent_records, event_participations, events, field_notes, historical_contacts,
                           participants, survey_responses)
from sqlalchemy import select
from sqlalchemy.engine import Connection

CONSENT = {"opted_in": True, "opted_out": False}
ATTEND = {"attended": True, "absent": False}


@dataclass
class ParticipantView:
    conn: Optional[Connection]

    def __post_init__(self):
        c = self.conn
        self.events = {r.event_id: r for r in c.execute(select(events))}
        consent = {(r.event_id, str(r.participant_id)): r.consent_status for r in c.execute(select(consent_records))}
        surveys: dict[tuple[str, str], SurveyAnswer] = {}
        for r in c.execute(select(survey_responses).where(survey_responses.c.participant_id.is_not(None))
                           .order_by(survey_responses.c.responded_at)):
            raw = r.raw_answers if isinstance(r.raw_answers, dict) else json.loads(r.raw_answers or "{}")
            surveys[(r.event_id, str(r.participant_id))] = SurveyAnswer(   # 같은 행사 여러 응답이면 최신 응답
                response_id=str(r.response_id), desired_topic=r.desired_topic, helpful_content=raw.get("q4"),
                adoption_intent=r.adoption_intent, contact_requested=r.contact_requested)
        stmt = (select(event_participations.c.event_id, event_participations.c.attendance_status,
                       event_participations.c.participation_id,
                       event_participations.c.pre_event_question, participants)
                .join(participants, participants.c.participant_id == event_participations.c.participant_id))
        self.rows: list[ParticipantContext] = []
        for r in c.execute(stmt):
            pid, ev = str(r.participant_id), self.events[r.event_id]
            q = (r.pre_event_question or "").strip() or None
            self.rows.append(ParticipantContext(
                participant_id=pid, event_id=r.event_id, participation_id=str(r.participation_id), event_name=ev.name, event_type=ev.event_type,
                event_date=ev.event_date, name=r.name, email=r.normalized_email,
                company=r.company_name_raw or r.company_name_normalized or "", job_title=r.job_title,
                attended=ATTEND.get(r.attendance_status), marketing_consent=CONSENT.get(consent.get((r.event_id, pid))),
                pre_event_question=q, survey=surveys.get((r.event_id, pid))))
        self._by_key = {(r.participant_id, r.event_id): r for r in self.rows}
        self._companies = sorted({r.company_name_normalized for r in c.execute(select(participants.c.company_name_normalized))
                                  if r.company_name_normalized} | {r.company for r in self.rows if r.company})
        self._contacts: dict[tuple[str, str], list[dict]] = {}
        for r in c.execute(select(historical_contacts).where(historical_contacts.c.participant_id.is_not(None))
                           .order_by(historical_contacts.c.contact_date)):
            self._contacts.setdefault((str(r.participant_id), r.event_id), []).append(
                {"source": "과거 연락", "event_id": r.event_id, "contacted_at": r.contact_date.isoformat(),
                 "method": r.method, "memo": r.message, "result": r.outcome})
        for r in c.execute(select(field_notes).order_by(field_notes.c.recorded_at)):
            self._contacts.setdefault((str(r.participant_id), r.event_id), []).append(
                {"source": "현장 메모", "event_id": r.event_id, "contacted_at": r.recorded_at.date().isoformat(),
                 "method": "현장", "memo": r.message, "result": r.commitment, "author": r.author_id})
        self.conn = None                       # 세션 커밋 후 닫히는 연결을 들고 있지 않는다
        from app.core.config import EVENT_META_PATH
        self.meta = json.loads(EVENT_META_PATH.read_text(encoding="utf-8")) if EVENT_META_PATH.exists() else {}

    # --- 조회 -----------------------------------------------------------
    def get(self, participant_id: str, event_id: str) -> Optional[ParticipantContext]:
        return self._by_key.get((str(participant_id), event_id))

    def for_event(self, event_id: Optional[str] = None) -> list[ParticipantContext]:
        return [r for r in self.rows if event_id in (None, r.event_id)]

    def event_info(self, event_id: str) -> EventInfo:
        ev = self.events[event_id]
        return EventInfo(event_id, ev.name, ev.event_date, ev.materials_url, ev.survey_url)

    def previous_events(self, participant_id: str, before: date) -> list[str]:
        prev = [r for r in self.rows if r.participant_id == str(participant_id) and r.attended and r.event_date < before]
        return [r.event_name for r in sorted(prev, key=lambda r: r.event_date)]

    def attended_events(self, participant_id: str) -> set[str]:
        return {r.event_id for r in self.rows if r.participant_id == str(participant_id) and r.attended}

    def companies(self) -> list[str]:
        return self._companies

    def contacts_for(self, ctx: ParticipantContext) -> list[dict]:
        """과거 연락(A가 참가자와 연결한 historical_contacts) + 현장 메모(field_notes)."""
        return self._contacts.get((ctx.participant_id, ctx.event_id), [])

    def recipient(self, ctx: ParticipantContext) -> Recipient:
        return Recipient(ctx.participant_id, ctx.name, ctx.job_title, ctx.company, ctx.email, ctx.marketing_consent,
                         ctx.attended, self.previous_events(ctx.participant_id, ctx.event_date))

    def consented_people(self) -> list[ParticipantContext]:
        """마케팅 수신 동의 참가자, 사람당 1명 — 가장 최근 행사의 동의 값 기준 (FR-079·081, DR-004)."""
        latest: dict[str, ParticipantContext] = {}
        for r in sorted(self.rows, key=lambda r: r.event_date):
            latest[r.participant_id] = r
        return [r for r in latest.values() if r.marketing_consent is True]

    def upcoming_event(self, after: date) -> Optional[EventInfo]:
        future = sorted((e for e in self.events.values() if e.event_date > after), key=lambda e: e.event_date)
        if future:
            e = future[0]
            return EventInfo(e.event_id, e.name, e.event_date, e.materials_url, e.survey_url)
        ups = sorted((e for e in self.meta.get("upcoming_events", []) if date.fromisoformat(e["event_date"]) > after),
                     key=lambda e: e["event_date"])
        return EventInfo(ups[0]["event_id"], ups[0]["name"], date.fromisoformat(ups[0]["event_date"])) if ups else None

    @property
    def sender_name(self) -> str:
        return self.meta.get("sender_name", "마케팅본부장")


def get_view(db=None):
    """FastAPI 의존성: 요청 세션의 연결로 조회 (라우터에서 Depends(view_dep) 사용)."""
    return ParticipantView(db.connection())


def view_dep():
    from app.db.orm import get_db
    from fastapi import Depends
    from sqlalchemy.orm import Session

    def _dep(db: Session = Depends(get_db)) -> ParticipantView:
        return ParticipantView(db.connection())
    return _dep


VIEW = view_dep()
