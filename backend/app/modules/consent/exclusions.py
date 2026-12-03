"""발송 제외 목록: 한 행사(또는 회차)에서 이 종류의 메일을 받지 않는 사람과 사유 (FR-106 ②).

승인 큐 행사 묶음의 "제외 N명 → 사람별 사유"가 부른다. 판단은 consent.rules.decide 와 같고 사유는 FR-106 공통 이름이다.
읽기만 한다 — 초안을 만들거나 바꾸지 않는다.
"""
from __future__ import annotations

import app.core.config  # noqa: F401

from collections import Counter
from datetime import date
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.communications import schedule, service
from app.modules.communications.models import Draft
from app.modules.consent import reasons as R, rules
from app.modules.consent.rules import Facts, Person
from app.modules.participants.b_view import ParticipantView
from app.modules.sales.models import SalesHandoff

EVENT_KINDS = ("thank_you", "custom", "answer")
ISSUE_KINDS = ("regular", "newsletter")
KIND_LABEL = {r["kind"]: r["label"] for r in rules.rule_table()}
_ORDER = {name: i for i, name in enumerate(R.ALL_REASONS)}


class ExclusionError(ValueError):
    """kind·event_id·issue_date 조합이 맞지 않을 때 (422)."""


def exclusions(db: Session, src: ParticipantView, kind: str, *, event_id: Optional[str] = None,
               issue_date: Optional[date] = None) -> dict:
    if kind not in EVENT_KINDS + ISSUE_KINDS:
        raise ExclusionError(f"kind 는 {' | '.join(EVENT_KINDS + ISSUE_KINDS)} 중 하나여야 합니다")
    if kind in EVENT_KINDS:
        if not event_id:
            raise ExclusionError("행사 메일은 event_id 가 필요합니다")
        if event_id not in src.events:
            raise LookupError(f"등록되지 않은 행사입니다: {event_id}")
        rows, event_date = src.for_event(event_id), src.events[event_id].event_date
    else:
        if not issue_date:
            raise ExclusionError("정기 콘텐츠·뉴스레터는 issue_date(YYYY-MM-DD)가 필요합니다")
        latest: dict[str, object] = {}                       # 사람당 한 줄 — 가장 최근 행사의 값 (DR-004)
        for r in sorted(src.rows, key=lambda r: r.event_date):
            latest[r.participant_id] = r
        rows, event_date = list(latest.values()), None

    handed_off = {(h.participant_id, h.event_id) for h in db.scalars(select(SalesHandoff))}
    sent = set(db.scalars(select(Draft.participant_id).where(Draft.kind == kind, Draft.sent_at.is_not(None),
                                                             *( [Draft.event_id == event_id] if event_id else [Draft.issue_date == issue_date]))))
    no_article = {d.participant_id for d in db.scalars(select(Draft).where(Draft.kind == "regular", Draft.issue_date == issue_date,
                                                                          Draft.status == "excluded"))
                  if any(str(x).startswith(R.NO_ARTICLE) for x in (d.reasons or []))} if kind == "regular" else set()
    past_deadline = bool(event_date and kind in ("custom", "answer") and schedule.now() > schedule.custom_deadline_at(event_date))

    people, held, by_reason = [], [], Counter()
    for ctx in rows:
        q = (ctx.pre_event_question or "").strip()
        ans = service.approved_answer(db, q) if kind == "answer" and q else None
        facts = Facts(handed_off=(ctx.participant_id, ctx.event_id) in handed_off,
                      already_sent=ctx.participant_id in sent,
                      past_deadline=past_deadline and ctx.participant_id not in sent,
                      answered_on_site=bool(ans and ans.field_answer_by),
                      has_article=ctx.participant_id not in no_article)
        d = rules.decide(kind, Person(ctx.attended, ctx.marketing_consent, ctx.email, bool(q)), facts)
        if d.allowed and facts.handed_off and R.HANDED_OFF in R.HOLDS_BY_KIND.get(kind, ()):
            # 영업팀에 넘어간 고객은 제외가 아니라 '보류' — 초안은 만들어지고, 본부장이 승인 큐에서 풀어 보낼 수 있다
            held.append({"participant_id": ctx.participant_id, "name": ctx.name, "company": ctx.company,
                         "job_title": ctx.job_title, "hold": R.hold_label(R.HANDED_OFF)})
            continue
        if d.allowed or d.reason is None:                    # 허용이거나, 다른 종류(맞춤↔답변)로 가는 동의자는 목록에 넣지 않는다
            continue
        by_reason[d.reason] += 1
        people.append({"participant_id": ctx.participant_id, "name": ctx.name, "company": ctx.company,
                       "job_title": ctx.job_title, "reason": d.reason, "note": d.note, "rerouted_to": d.reroute})
    people.sort(key=lambda p: (_ORDER[p["reason"]], p["name"] or ""))
    held.sort(key=lambda p: p["name"] or "")
    return {"event_id": event_id, "issue_date": issue_date.isoformat() if issue_date else None, "kind": kind,
            "kind_label": KIND_LABEL[kind], "total": len(people),
            "by_reason": dict(sorted(by_reason.items(), key=lambda kv: _ORDER[kv[0]])), "people": people,
            # 보류: 제외가 아니라 승인 단계에서 잡히고 본부장이 풀 수 있는 사람 (영업팀에 넘어간 고객의 맞춤·답변 메일)
            "held_total": len(held), "held": held}
