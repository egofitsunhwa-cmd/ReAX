"""내 영역(FR-099~108·199)을 김선화 코드 자리에 '갈아 끼우는' 곳. 그 파일들은 한 줄도 고치지 않는다.

서버를 켤 때 install() 이 한 번 불리면, 김선화 코드의 함수(이름은 그대로) 자리에서 내 판단이 먼저 돈다.
- 끄려면 REAX_CONSENT_POLICY=legacy → 아무것도 바꾸지 않아 김선화 원래 동작이 그대로 나온다.
- 원래 함수는 _ORIGINALS 에 보관하고, uninstall() 이 되돌린다 (테스트·문제 확인용).
- 바꿔 끼운 자리는 로그 한 줄씩 남는다. 대상 함수가 없으면(이름이 바뀐 경우) 서버를 멈추지 않고 경고만 남긴다.

바꿔 끼우는 자리 (내 요구사항)                         김선화 쪽 자리
  FR-108 발송 직전 재확인                              communications.batch._recheck
  FR-099 승인할 때도 재검사 · FR-199 답변 메일 한 통씩 승인  communications.batch.approve_batch, thank_you.approve_draft
  FR-101·105 '미동의자 질문 답변' 스위치 · 영업팀에 넘어간 고객 보류  communications.service._individual_content
  FR-106 ① 제외 사유를 공통 이름으로                    draft_writer.write_thank_you/custom/answer/regular/newsletter
  FR-106 ④ 감사 메일 누락 알림에서 제외자 빼기           communications.thank_you.monitor
  FR-107 같은 사람의 동의가 다르면 최신 날짜 우선         participants.b_view.ParticipantView.__post_init__
  FR-113 대표·임원 직함(연락 기준)으로 한 통씩 확인       communications.service.individual_reasons
"""
from __future__ import annotations

import app.core.config  # noqa: F401

import logging
import os
from typing import Any, Callable, Optional

from ai.agents import draft_writer as W
from app.modules.communications import batch, service, thank_you
from app.modules.communications.models import Draft
from app.modules.consent import hooks, reasons as R, rules, titles
from app.modules.participants import b_view
from app.modules.participants.b_view import ParticipantView
from sqlalchemy import select

log = logging.getLogger(__name__)
_ORIGINALS: dict[tuple[Any, str], Callable] = {}
_BLOCKED_NOTE = "승인 때 확인에서 막힘: "


def enabled() -> bool:
    return os.getenv("REAX_CONSENT_POLICY", "consent").strip().lower() != "legacy"


# ---------------------------------------------------------------- FR-108 발송 직전 재확인
def _recheck(db, src, d) -> bool:
    """batch._recheck 와 같은 모양(True = 보내도 됨). 막히면 FR-106 공통 사유 이름이 든 이유를 초안에 남긴다."""
    why = hooks.recheck_reason(db, src, d)
    if why and why not in (d.reasons or []):
        d.reasons = [*(d.reasons or []), why]
    return why is None


# ---------------------------------------------------------------- FR-099 승인할 때 재검사 · FR-199 답변 메일 한 통씩
def _wrap_approve_batch(orig: Callable) -> Callable:
    def approve_batch(db, src, kind, actor, *, event_id=None, issue_date=None, draft_ids=None):
        try:
            batch._check(kind, event_id, issue_date)
        except ValueError:
            return orig(db, src, kind, actor, event_id=event_id, issue_date=issue_date, draft_ids=draft_ids)  # 원래 오류 그대로
        failed, ready = 0, []
        for d in batch._drafts(db, kind, event_id, issue_date, draft_ids):
            if d.status != "ready" or d.sent_at or d.approved_at:
                continue
            why = hooks.recheck_reason(db, src, d)
            if why:                                    # 승인 때 확인에서 막히면 '준비 완료'가 아니다
                d.status = "blocked"
                d.reasons = [*(d.reasons or []), _BLOCKED_NOTE + why]
                failed += 1
            else:
                ready.append(d.id)
        if kind == "answer":                           # FR-199 답변 메일은 일괄 승인하지 않고 한 통씩
            db.commit()
            return {"kind": kind, "event_id": event_id, "issue_date": issue_date.isoformat() if issue_date else None,
                    "needs_individual": len(ready), "individual_draft_ids": ready, **({"recheck_failed": failed} if failed else {})}
        out = orig(db, src, kind, actor, event_id=event_id, issue_date=issue_date, draft_ids=draft_ids)
        if failed:
            out["recheck_failed"] = failed
        return out
    return approve_batch


def _wrap_approve_draft(orig: Callable) -> Callable:
    def approve_draft(db, d, actor):
        if d.kind != "thank_you" and d.status == "ready" and not d.sent_at:
            why = hooks.recheck_reason(db, ParticipantView(db.connection()), d)
            if why:
                raise ValueError(_BLOCKED_NOTE + why)
        return orig(db, d, actor)
    return approve_draft


# ---------------------------------------------------------------- FR-101·105 미동의자 질문 답변 스위치
def _wrap_individual_content(orig: Callable) -> Callable:
    def _individual_content(db, src, ctx):
        if ctx.marketing_consent is not True and not hooks.answer_enabled(db):
            return None                                # 꺼져 있으면 미동의자는 감사 메일만
        # 영업팀에 넘어간 고객의 맞춤·답변 메일은 '제외'가 아니라 '보류'다. 초안은 평소처럼 만들고,
        # 보류와 본부장이 풀어서 보내기는 승인 쪽(approval.sales_hold)이 맡는다 (사용자 결정 12-02)
        return orig(db, src, ctx)
    return _individual_content


# ---------------------------------------------------------------- FR-106 ① 제외 사유 공통 이름
_NAMED = tuple(R.ALL_REASONS)


def common_reason(text: str, r: Optional[W.Recipient]) -> str:
    """김선화 코드의 제외 문구를 FR-106 공통 이름으로. 이미 공통 이름이거나 사람 단위 사유가 아니면 그대로."""
    if text.startswith(_NAMED):
        return text
    if "참석자가 아님" in text:
        return R.label(R.ABSENT, text)
    if "이미 답한 질문" in text:
        return R.label(R.ANSWERED_ON_SITE, text)
    if "회차에 맞는 글이 없음" in text:
        return R.label(R.NO_ARTICLE, text)
    if r is not None and any(k in text for k in ("수신 미동의", "미동의 질문자", "질문이 없는 미동의자", "구독자·수신 동의자가 아님")):
        return R.label(R.UNCONFIRMED if r.marketing_consent is None else R.DECLINED, text)
    return text


def _wrap_writer(orig: Callable) -> Callable:
    def writer(*args, **kwargs):
        c = orig(*args, **kwargs)
        if c.status == "excluded" and c.reasons:
            rec = kwargs.get("r") or next((a for a in args if isinstance(a, W.Recipient)), None)
            c.reasons = [common_reason(c.reasons[0], rec), *c.reasons[1:]]
        return c
    return writer


# ---------------------------------------------------------------- FR-106 ④ 누락에서 제외자 빼기
def _wrap_monitor(orig: Callable) -> Callable:
    def monitor(db, src, event_id=None, only_issues=False):
        rows = orig(db, src, event_id, False)
        for row in rows:
            ev = row["event_id"]
            attendees = {r.participant_id for r in src.for_event(ev) if r.attended is True}
            live = set(db.scalars(select(Draft.participant_id).where(Draft.kind == "thank_you", Draft.event_id == ev,
                                                                     Draft.status != "excluded")))
            excluded = hooks.excluded_participants(db, ev)
            missing = sorted(attendees - live - excluded)
            row["excluded"] = len(excluded & attendees)                 # 제외는 누락이 아니라 사유가 남은 사람
            if len(missing) != row["missing"]:
                row["missing"], row["missing_participants"] = len(missing), missing[:50]
                row["issues"] = [i for i in row["issues"] if "초안이 없음" not in i or missing]
                if not missing and row["state"] == "일부 누락":
                    d = row["delay"]
                    row["state"] = ("승인 지연" if d.get("승인 지연") else "발송 지연" if d.get("발송 지연")
                                    else "승인 대기" if row["unapproved"] else "발송 대기" if row["unsent"] else "발송 완료")
        return [r for r in rows if r["issues"]] if only_issues else rows
    return monitor


# ---------------------------------------------------------------- FR-107 동의 값이 서로 다르면 최신 날짜 우선
def _wrap_view_init(orig: Callable) -> Callable:
    def __post_init__(self):
        orig(self)
        by_person: dict[str, list] = {}
        for r in self.rows:
            by_person.setdefault(r.participant_id, []).append(r)
        for rows in by_person.values():
            latest = rules.normalize_consent(
                [("opted_in" if r.marketing_consent is True else "opted_out" if r.marketing_consent is False else None, r.event_date)
                 for r in rows])
            if latest is not None:                      # 같은 사람의 다른 행사 동의가 다르면 가장 최근 값을 모든 행사에 적용
                for r in rows:
                    r.marketing_consent = latest
    return __post_init__


# ---------------------------------------------------------------- FR-113 대표·임원은 한 통씩 확인 (직함은 연락 기준 값)
def _wrap_individual_reasons(orig: Callable) -> Callable:
    def individual_reasons(ctx, policy):
        out = orig(ctx, policy)
        prefix = service.INDIVIDUAL_PREFIX
        why = out[0][len(prefix):].split(" · ") if out else []
        why = [w for w in why if w != "대표·임원"]       # 김선화 쪽 고정 직함 판정은 빼고 연락 기준의 직함으로 다시 판정
        if ctx is not None and (ctx.job_title or "").strip() in titles.exec_titles():
            why.insert(0, "대표·임원")
        return [prefix + " · ".join(why)] if why else []
    return individual_reasons


# ---------------------------------------------------------------- 설치 · 되돌리기
def _targets() -> list[tuple[Any, str, Callable[[Callable], Callable]]]:
    return [
        (batch, "_recheck", lambda orig: _recheck),
        (batch, "approve_batch", _wrap_approve_batch),
        (thank_you, "approve_draft", _wrap_approve_draft),
        (service, "_individual_content", _wrap_individual_content),
        (thank_you, "monitor", _wrap_monitor),
        (b_view.ParticipantView, "__post_init__", _wrap_view_init),
        (service, "individual_reasons", _wrap_individual_reasons),
        *[(W, n, _wrap_writer) for n in ("write_thank_you", "write_custom", "write_answer", "write_regular", "write_newsletter")],
    ]


def install() -> list[str]:
    """바꿔 끼운 자리의 목록을 돌려준다. legacy 모드이면 빈 목록."""
    if not enabled():
        log.info("연락 기준 정책: legacy 모드 — 김선화 원래 동작 그대로")
        return []
    done: list[str] = []
    for module, name, make in _targets():
        orig = getattr(module, name, None)
        if orig is None:
            log.warning("연락 기준 정책: %s.%s 가 없어 건너뜀 (이름이 바뀌었는지 확인)", module.__name__, name)
            continue
        if (module, name) in _ORIGINALS:
            continue                                   # 이미 바꿔 끼움
        _ORIGINALS[(module, name)] = orig
        setattr(module, name, make(orig))
        done.append(f"{module.__name__}.{name}")
        log.info("연락 기준 정책: %s.%s 에 내 판단을 끼움", module.__name__, name)
    return done


def uninstall() -> None:
    for (module, name), orig in list(_ORIGINALS.items()):
        setattr(module, name, orig)
        del _ORIGINALS[(module, name)]


def installed() -> list[str]:
    return sorted(f"{m.__name__}.{n}" for m, n in _ORIGINALS)
