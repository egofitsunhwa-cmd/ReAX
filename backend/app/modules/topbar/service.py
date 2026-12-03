"""상단바의 전체 검색과 알림.

검색: 참가자(이름·회사·직함·이메일) · 행사(ID·이름·유형) · 메일(제목·받는 참가자 이름). 2글자 이상.
 - 이메일은 가려서 돌려준다. 영업팀장은 넘겨받은(영업 인계) 참가자만 찾을 수 있고 행사·메일은 나오지 않는다 (FR-175).
알림: "지금 내가 처리해야 하는 일"의 건수를 역할별로 보여 준다. 읽음 표시 없이, 일을 처리하면 숫자가 줄어든다.
"""
from __future__ import annotations

import app.core.config  # noqa: F401

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.modules.communications import thank_you
from app.modules.communications.models import AnswerEntry, Draft
from app.modules.consent import answers, criteria
from app.modules.participants.b_view import ParticipantView
from app.modules.sales import service as sales
from app.modules.sales import c_notifications as sales_alerts  # C: 영업 인계 영역 알림 (김선화 확인 필요)
from app.modules.sales.models import SalesHandoff
from app.modules.surveys.queries import contact_check_queue
from app.workflows import approval

MIN_QUERY, LIMIT = 2, 20
KIND_LABEL = {"thank_you": "감사 메일", "custom": "맞춤 연락", "answer": "답변 메일", "regular": "정기 콘텐츠", "newsletter": "뉴스레터"}


def mask_email(email: str) -> str:
    local, _, domain = (email or "").partition("@")
    return f"{local[:1]}***@{domain}" if domain else "이메일 없음"


def _section(rows: list) -> dict:
    return {"total": len(rows), "items": rows[:LIMIT]}


def search(db: Session, src: ParticipantView, query: str, role: str) -> dict:
    q = (query or "").strip().lower()
    empty = {"query": query.strip(), "too_short": len(q) < MIN_QUERY, "participants": _section([]),
             "events": _section([]), "mails": _section([])}
    if len(q) < MIN_QUERY:
        return empty
    allowed = None
    if role == "sales":
        allowed = {str(x) for x in db.scalars(select(SalesHandoff.participant_id))}

    people: dict[str, list] = {}
    for r in src.rows:
        people.setdefault(r.participant_id, []).append(r)
    found = []
    for pid, recs in people.items():
        if allowed is not None and pid not in allowed:
            continue
        last = max(recs, key=lambda r: r.event_date)
        fields = [last.name, last.company, last.job_title or ""] + ([] if role == "sales" else [last.email])
        if any(q in (f or "").lower() for f in fields):
            found.append({"participant_id": pid, "name": last.name, "company": last.company, "job_title": last.job_title,
                          "email": mask_email(last.email), "events": len(recs),
                          "attended": sum(1 for r in recs if r.attended), "last_event": last.event_name})
    found.sort(key=lambda x: (not x["name"].lower().startswith(q), x["name"], x["company"]))
    result = {**empty, "too_short": False, "participants": _section(found)}
    if role == "sales":
        return result

    evs = [{"event_id": e.event_id, "name": e.name, "event_date": e.event_date.isoformat(), "event_type": e.event_type}
           for e in sorted(src.events.values(), key=lambda e: e.event_id)
           if any(q in str(v or "").lower() for v in (e.event_id, e.name, e.event_type))]
    names = {pid: recs[-1].name for pid, recs in people.items()}
    mails = []
    for d in db.scalars(select(Draft).where(Draft.status != "excluded").order_by(Draft.id.desc())):
        who = names.get(str(d.participant_id), "") if d.participant_id else "구독자"
        if q in d.subject.lower() or q in who.lower():
            mails.append({"draft_id": d.id, "kind": d.kind, "kind_label": KIND_LABEL.get(d.kind, d.kind),
                          "event_id": d.event_id, "issue_date": d.issue_date.isoformat() if d.issue_date else None,
                          "subject": d.subject, "recipient": who, "status": d.status,
                          "approved": d.approved_at is not None, "sent": d.sent_at is not None})
    return {**result, "events": _section(evs), "mails": _section(mails)}


# ---------------------------------------------------------------- 알림
def notifications(db: Session, src: ParticipantView, role: str) -> dict:
    items: list[dict] = []

    def add(key: str, label: str, count: int, href: str, urgent: bool = False):
        if count > 0:
            items.append({"key": key, "label": label, "count": count, "href": href, "urgent": urgent})

    if role == "head":
        q = approval.queue(db, src)
        add("approval_pending", "승인을 기다리는 메일", q["summary"]["total"], "/approvals", bool(q["summary"].get("delayed")))
        add("criteria_requests", "연락 기준 변경 요청", criteria.list_requests(db, "pending")["pending_count"], "/contact-criteria")
        add("answer_approval", "승인을 기다리는 답변", len(list(db.scalars(select(AnswerEntry.id).where(AnswerEntry.status == "draft")))), "/drafts?tab=custom")
    if role == "ops":
        add("answer_needed", "답이 필요한 질문", len(answers.needed(db, src, role="ops")), "/answer-assignments")
        q = approval.queue(db, src)
        add("approval_rework", "반려·다시 요청이 필요한 메일", len(q.get("rejected", [])) + q["summary"].get("needs_re_request", 0), "/approvals")
        add("contact_check", "연락처 확인이 필요한 설문", len(contact_check_queue(db.connection(), None)), "/participants")
    if role in ("head", "ops"):
        late = [e for e in thank_you.send_summary(db, src)["events"] if e["due"] and (e["missing"] or e["delayed"])]
        if late:                                       # 가장 오래 밀린 행사의 메일 초안으로 바로 간다
            add("thank_you_late", f"감사 메일 지연·누락 행사 ({', '.join(e['event_id'] for e in late[:3])}{' 외' if len(late) > 3 else ''})",
                len(late), f"/drafts?event={late[0]['event_id']}", True)
    if role == "sales":
        add("handoff_new", "아직 연락하지 않은 영업 인계", len(sales.list_handoffs(db, status="인계 대기")), sales_alerts.view("인계 대기"))  # C: 거른 목록으로 (김선화 확인 필요)
        add("handoff_overdue", "기한이 지난 영업 인계", len(sales.list_handoffs(db, overdue_on=as_of())), sales_alerts.view("기한 초과"), True)  # C: 거른 목록으로 (김선화 확인 필요)
        add("answer_assigned", "나에게 지정된 질문", len(answers.needed(db, src, role="sales")), "/answer-assignments")
    items.sort(key=lambda x: not x["urgent"])
    for alert in sales_alerts.for_role(db, role, as_of()):   # C: 영업 인계 영역 알림 (김선화 확인 필요)
        add(*alert)
    items.sort(key=lambda x: not x["urgent"])  # C: 영업 알림까지 다시 줄 세움 (김선화 확인 필요)
    return {"role": role, "count": len(items), "items": items}
