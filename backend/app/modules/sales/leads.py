"""영업 후보 목록과 '맡기' — C(한지원). 요구사항 밖 추가(번호 미정) + FR-129·130·131·132·134·135.

바로 인계 건은 기존 build_handoffs(B)가 lead_rules 로 판정해 sales_handoffs 에 넣는다.
영업 후보는 저장하지 않고 요청마다 계산한다 (참가자·설문·관심사 데이터가 바뀌면 바로 반영).
영업팀이 '맡기'를 누르면 그때 sales_handoffs 에 한 줄을 만든다.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.modules.content.models import InterestRecord
from app.modules.participants.b_view import ParticipantView
from app.modules.sales import status_rules
from app.modules.sales.models import SalesHandoff
from app.modules.sales.service import build_handoffs, build_packet
from app.rules import lead_rules

log = logging.getLogger(__name__)


def auto_handoff(engine, event_id: Optional[str] = None) -> None:
    """FR-136·137 기록이 들어오면 바로 인계 — 명단·설문·현장 메모가 저장된 뒤 백그라운드에서 호출.
    관심사 자동 분석(auto_analyze) 다음에 돌도록 같은 백그라운드 작업 줄 뒤에 붙인다.
    실패해도 업로드 결과에는 영향이 없다 (예외는 로그만, 개인정보는 남기지 않음). REAX_AUTO_HANDOFF=0 이면 하지 않는다."""
    if os.getenv("REAX_AUTO_HANDOFF", "1") == "0":
        return
    try:
        with Session(engine) as db:
            build_handoffs(db, ParticipantView(db.connection()), event_id)
    except Exception as e:  # noqa: BLE001
        log.warning("영업 자동 인계 실패: %s", type(e).__name__)


def _decide(db: Session, src: ParticipantView, ctx):
    rec = db.scalar(select(InterestRecord).where(InterestRecord.participant_id == ctx.participant_id,
                                                 InterestRecord.event_id == ctx.event_id))
    dec = lead_rules.evaluate(
        event_date=ctx.event_date, job_title=ctx.job_title, has_question=bool(ctx.pre_event_question),
        adoption=(rec.adoption if rec else {}) or {}, survey=ctx.survey.model_dump() if ctx.survey else None,
        previous_events=src.previous_events(ctx.participant_id, ctx.event_date), contacts=src.contacts_for(ctx),
        exec_titles=lead_rules.exec_titles(db), due_days=lead_rules.handed_due_days(db))
    return rec, dec


def _handed_keys(db: Session) -> set[tuple[str, str]]:
    return {(str(p), e) for p, e in db.execute(select(SalesHandoff.participant_id, SalesHandoff.event_id))}


def candidates(db: Session, src: ParticipantView, event_id: Optional[str] = None) -> list[dict]:
    """아직 넘어가지 않은 영업 후보. 순위 → 행사일 → 이름 순."""
    handed, out = _handed_keys(db), []
    for ctx in src.for_event(event_id):
        if ctx.attended is not True or (ctx.participant_id, ctx.event_id) in handed:
            continue
        _, dec = _decide(db, src, ctx)
        if dec.stage != "candidate":
            continue
        out.append({"participant_id": ctx.participant_id, "event_id": ctx.event_id, "event_name": ctx.event_name,
                    "event_date": ctx.event_date.isoformat(), "name": ctx.name, "company": ctx.company,
                    "job_title": ctx.job_title, "lead_types": dec.lead_types, "priority": dec.priority,
                    "rank": dec.rank, "basis": status_rules.shown_basis(db, dec.reasons)})
    return sorted(out, key=lambda c: (c["rank"], c["event_date"], c["name"]))


def missing(db: Session, src: ParticipantView, event_id: Optional[str] = None) -> list[dict]:
    """FR-143 바로 인계 조건에 맞는데 인계 목록에 없는 사람 (자동 인계가 실패했거나 아직 안 돈 경우)."""
    handed, out = _handed_keys(db), []
    for ctx in src.for_event(event_id):
        if ctx.attended is not True or (ctx.participant_id, ctx.event_id) in handed:
            continue
        _, dec = _decide(db, src, ctx)
        if dec.stage == "handed":
            out.append({"participant_id": ctx.participant_id, "event_id": ctx.event_id, "event_name": ctx.event_name,
                        "name": ctx.name, "company": ctx.company, "lead_types": dec.lead_types,
                        "priority": dec.priority, "basis": status_rules.shown_basis(db, dec.reasons)})
    return sorted(out, key=lambda m: (lead_rules.rank_of(m["priority"]), m["name"]))


def hand_over(db: Session, src: ParticipantView, participant_id: str, event_id: str, reason: str, actor: str,
              role: str = "ops") -> SalesHandoff:
    """매니저(또는 본부장) 판단으로 넘기기 — 요구사항 밖 추가(번호 미정), 권한정책 v0.9 5.1.

    조건에 맞지 않아도 넘길 수 있고, 이유는 꼭 적는다. 상태는 '영업팀 요청'으로 표시한다 (5.1).
    다른 조건에도 걸리면 그 순위를 쓰고, 아무 조건도 없으면 5순위 [가정]. 기한은 넘긴 날 + 영업일 1일.
    """
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("넘기는 이유를 적어 주십시오")
    ctx = src.get(participant_id, event_id)
    if ctx is None:
        raise LookupError("이 행사의 참가자가 아닙니다")
    if (str(participant_id), event_id) in _handed_keys(db):
        raise ValueError("이미 영업팀에 넘어간 고객입니다")
    rec, dec = _decide(db, src, ctx)
    rank = dec.rank or lead_rules.LOWEST_RANK
    dec.lead_types = ["매니저 판단"] + dec.lead_types
    dec.reasons = [f"매니저 판단 ({actor}): {reason[:200]}"] + dec.reasons
    h = SalesHandoff(participant_id=ctx.participant_id, event_id=ctx.event_id, lead_types=dec.lead_types,
                     priority=lead_rules.priority_label(rank), due_date=lead_rules.add_business_days(as_of(), 1),
                     status="영업팀 요청", status_note=reason[:200],
                     packet=build_packet(db, src, ctx, rec, dec), rules_version=lead_rules.RULES_VERSION)
    db.add(h)
    db.flush()
    # 누가 언제 요청했는지 상태 이력에 남긴다 (플로우 점검 12-03: 요청 이력이 비어 있었음)
    status_rules.record(db, h, "인계 대기", "영업팀 요청", note=reason[:200], follow_up_date=None, actor=actor,
                        role=role, on=as_of())
    db.commit()
    return h


def take(db: Session, src: ParticipantView, participant_id: str, event_id: str, actor: str) -> SalesHandoff:
    """영업팀이 후보를 맡는다 → 인계 목록에 넣고 '인계 대기'. 기한은 맡은 날 + 영업일 1일 (FR-143 놓친 고객 기준)."""
    ctx = src.get(participant_id, event_id)
    if ctx is None or ctx.attended is not True:
        raise LookupError("이 행사에 참석한 참가자가 아닙니다")
    if (str(participant_id), event_id) in _handed_keys(db):
        raise ValueError("이미 영업팀에 넘어간 고객입니다")
    rec, dec = _decide(db, src, ctx)
    if dec.stage != "candidate":
        raise ValueError("영업 후보가 아닙니다")
    dec.reasons = [f"영업팀이 맡음 ({actor})"] + dec.reasons
    h = SalesHandoff(participant_id=ctx.participant_id, event_id=ctx.event_id, lead_types=dec.lead_types,
                     priority=dec.priority, due_date=lead_rules.add_business_days(as_of(), 1),
                     packet=build_packet(db, src, ctx, rec, dec), rules_version=lead_rules.RULES_VERSION)
    db.add(h)
    db.commit()
    return h


WAITING = ("인계 대기", "영업팀 요청")   # 아직 영업팀이 손대지 않은 상태


def funnel(db: Session) -> dict:
    """대시보드 '영업 리드' 퍼널 — 지원 님 지시 (화면 점검 12-03).
    ① handed    영업으로 넘긴 건 (sales_handoffs 전체)
    ② responded 그중 영업이 대응한 건: 영업팀이 상태를 바꿨거나(이력에 sales 역할) 결과를 입력했거나,
                지금 상태가 대기 상태(인계 대기·영업팀 요청)가 아닌 건
    ③ entered   그중 영업팀이 후속 처리(연락 결과)를 한 번이라도 입력한 건
    ③ ⊂ ② ⊂ ① 이 되도록 셉니다."""
    from app.modules.sales.c_models import SalesStatusChange
    from app.modules.sales.models import SalesResult

    handoffs = db.execute(select(SalesHandoff.id, SalesHandoff.status)).all()
    with_result = set(db.scalars(select(SalesResult.handoff_id).distinct()))
    by_sales = set(db.scalars(select(SalesStatusChange.handoff_id)
                              .where(SalesStatusChange.changed_role == "sales").distinct()))
    responded = {hid for hid, status in handoffs
                 if status not in WAITING or hid in by_sales or hid in with_result}
    return {"handed": len(handoffs), "responded": len(responded),
            "entered": len(with_result & {hid for hid, _ in handoffs})}
