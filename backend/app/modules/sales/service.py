"""영업 인계 목록 만들기·조회, 전달 양식, 결과 입력, 상태 변경."""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.communications.models import AnswerEntry, Draft
from app.modules.communications.service import approved_answer
from app.modules.content.models import Article, InterestRecord
from app.modules.participants.b_view import ParticipantView
from app.modules.sales.models import HANDOFF_STATUSES, OUTCOMES, SalesHandoff, SalesResult
from app.core.config import as_of
from app.modules.sales import status_rules
from app.rules import lead_rules as sales_rules  # C 확정 규칙 (FR-126~138). B 임시 규칙 sales_rules.py 는 그대로 둠

OUTCOME_TO_STATUS = {"연락 완료": "연락 완료", "회신 없음": "연락 완료", "소개서 발송": "연락 완료",
                     "견적 요청": "견적 요청", "미팅 확정": "미팅 확정", "다음 분기 재연락": "보류", "진행 안 함": "종료"}


def build_packet(db: Session, src: ParticipantView, ctx, rec: Optional[InterestRecord], decision) -> dict:
    """FR-212 영업 전달 양식 — 영업팀장이 요청한 네 가지(07 영업전달사례)를 빠짐없이 담는다:
    어느 행사에 왔는지 / 무엇을 물었는지 / 누가 어떤 답을 했는지 / 설문에 무엇이라고 답했는지."""
    ans: Optional[AnswerEntry] = approved_answer(db, ctx.pre_event_question)
    draft = db.scalar(select(Draft).where(Draft.kind == "custom", Draft.participant_id == ctx.participant_id,
                                          Draft.event_id == ctx.event_id))
    rec_d = (rec.recommendation if rec else {}) or {}
    art = db.get(Article, rec_d["article_id"]) if rec_d.get("article_id") else None
    s = ctx.survey
    return {
        "참가자": {"이름": ctx.name, "회사": ctx.company, "직함": ctx.job_title, "이메일": ctx.email,
                 "마케팅 수신 동의": ctx.marketing_consent},
        "행사": {"event_id": ctx.event_id, "행사명": ctx.event_name, "개최일": ctx.event_date.isoformat(),
               "이전 참석": src.previous_events(ctx.participant_id, ctx.event_date)},
        "질문": ctx.pre_event_question,
        "답변": ({"작성": ans.author, "승인": ans.approved_by, "현장 답변": ans.field_answer_by, "내용": ans.answer_text}
               if ans else None),
        "맞춤 메일": ({"draft_id": draft.id, "상태": draft.status} if draft else None),
        "설문": ({"듣고 싶은 주제": s.desired_topic, "도움이 된 내용": s.helpful_content,
                "도입 검토": s.adoption_intent, "연락 희망": s.contact_requested} if s else None),
        "관심사": ({"대표": rec.primary_topic, "근거": [f"{t['topic']} ← {t['evidence']}" for t in rec.tags[:3]]}
                if rec else None),
        "추천 글": ({"article_id": art.article_id, "제목": art.title, "링크": art.url,
                  "답변 상태": rec_d.get("answer_status")} if art else None),
        "도입 의도": (rec.adoption if rec else None),
        "과거 연락": src.contacts_for(ctx),
        "인계 근거": decision.reasons,
        "판정 규칙": sales_rules.RULES_VERSION,
    }


def build_handoffs(db: Session, src: ParticipantView, event_id: Optional[str] = None) -> Counter:
    stats = Counter()
    for ctx in src.for_event(event_id):
        if ctx.attended is not True:
            continue
        rec = db.scalar(select(InterestRecord).where(InterestRecord.participant_id == ctx.participant_id,
                                                     InterestRecord.event_id == ctx.event_id))
        dec = sales_rules.evaluate(
            event_date=ctx.event_date, job_title=ctx.job_title, has_question=bool(ctx.pre_event_question),
            adoption=(rec.adoption if rec else {}) or {}, survey=ctx.survey.model_dump() if ctx.survey else None,
            previous_events=src.previous_events(ctx.participant_id, ctx.event_date), contacts=src.contacts_for(ctx),
            exec_titles=sales_rules.exec_titles(db), due_days=sales_rules.handed_due_days(db))  # C: 임원 직함·인계 기한은 FR-105 연락 기준 값 (김선화 확인 필요)
        if not dec.is_lead:
            continue
        h = db.scalar(select(SalesHandoff).where(SalesHandoff.participant_id == ctx.participant_id,
                                                 SalesHandoff.event_id == ctx.event_id))
        if h:
            sales_rules.keep_handover(h, dec)          # C: 매니저 판단·영업팀 맡음 표시와 처음 기한은 다시 판정해도 유지
        packet = build_packet(db, src, ctx, rec, dec)
        if h:                                          # 상태·결과는 유지하고 근거만 갱신
            h.lead_types, h.priority, h.due_date, h.packet = dec.lead_types, dec.priority, dec.due_date, packet
            stats["updated"] += 1
        else:
            db.add(SalesHandoff(participant_id=ctx.participant_id, event_id=ctx.event_id, lead_types=dec.lead_types,
                                priority=dec.priority, due_date=dec.due_date, packet=packet,
                                rules_version=sales_rules.RULES_VERSION))
            stats["created"] += 1
        stats[dec.priority] += 1
    db.commit()
    return stats


def list_handoffs(db: Session, *, status=None, priority=None, event_id=None, overdue_on: Optional[date] = None):
    stmt = select(SalesHandoff)
    if status:
        stmt = stmt.where(SalesHandoff.status == status)
    if priority:
        stmt = stmt.where(SalesHandoff.priority == priority)
    if event_id:
        stmt = stmt.where(SalesHandoff.event_id == event_id)
    rows = list(db.scalars(stmt))
    if overdue_on:
        rows = [h for h in rows if h.due_date and h.due_date < overdue_on and h.status == "인계 대기"]
    return sorted(rows, key=lambda h: (sales_rules.rank_of(h.priority), h.due_date or date.max))  # FR-134 1~5순위


def add_result(db: Session, h: SalesHandoff, *, outcome: str, contacted_at: date, method: str, memo: Optional[str],
               promise_text: Optional[str], promise_owner: Optional[str], promise_due: Optional[date],
               recorded_by: str, status_after: Optional[str] = None, follow_up_date: Optional[date] = None) -> SalesResult:
    if outcome not in OUTCOMES:
        raise ValueError(f"결과는 {OUTCOMES} 중 하나")
    status = status_after or OUTCOME_TO_STATUS[outcome]
    if status not in HANDOFF_STATUSES or status == "영업팀 요청":
        raise ValueError("영업 결과로 설정할 수 없는 상태")
    if promise_text and not (promise_owner and promise_due):
        raise ValueError("후속 약속은 담당자와 기한을 함께 입력합니다 (FR-142)")
    r = SalesResult(handoff_id=h.id, outcome=outcome, status_after=status, contacted_at=contacted_at, method=method,
                    memo=memo, promise_text=promise_text, promise_owner=promise_owner, promise_due=promise_due,
                    recorded_by=recorded_by)
    status_rules.check(status, memo, follow_up_date, "sales", contacted_at, outcome=outcome)  # C: 종료 이유·보류 날짜 (FR-141), 회신 없음은 다시 연락할 날 필수 (김선화 확인 필요)
    status_rules.record(db, h, h.status, status, note=memo, follow_up_date=follow_up_date, actor=recorded_by,
                        role="sales", on=contacted_at)                                 # C: 이력·문의 실적 (FR-141·145)
    h.status = status
    db.add(r)
    db.commit()
    return r


def set_status(db: Session, h: SalesHandoff, status: str, note: Optional[str], role: str,
               actor: str = "unknown", follow_up_date: Optional[date] = None) -> SalesHandoff:
    """FR-214: 운영 매니저는 영업팀이 놓친 건을 '영업팀 요청'으로 바꿀 수 있다."""
    if status == "영업팀 요청" and role not in ("ops", "head"):
        raise PermissionError("'영업팀 요청'은 운영 매니저·본부장만 설정할 수 있습니다")
    if status not in HANDOFF_STATUSES:
        raise ValueError(f"상태는 {HANDOFF_STATUSES} 중 하나")
    status_rules.check(status, note, follow_up_date, role, as_of(), current=h.status)  # C: 역할·종료 이유·보류 날짜 (FR-141), 진행 중 건 덮어쓰기 막기 (김선화 확인 필요)
    status_rules.record(db, h, h.status, status, note=note, follow_up_date=follow_up_date, actor=actor, role=role, on=as_of())
    h.status, h.status_note = status, note
    db.commit()
    return h
