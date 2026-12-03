"""수신 동의 기반 발송 판단 (FR-099·100·102~104·107·108·199, 메일 정책 v1.0 2장·3장·5장).

메일 종류 × (참석·불참) × (동의·미동의·미확인) × (질문 유무) 표를 한 곳에 둔다.
초안 만들 때와 보내기 직전(재검사)이 같은 함수를 써서 판단이 어긋나지 않게 한다.
이 모듈은 DB·ParticipantView 를 모른다 — 값만 받아 판정만 한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Optional

from app.modules.consent import reasons as R

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CONSENT_VALUES = {"opted_in": True, "agree": True, "agreed": True, "y": True, "yes": True, "true": True, "동의": True,
                  "opted_out": False, "decline": False, "declined": False, "n": False, "no": False, "false": False,
                  "거부": False, "미동의": False}


def valid_email(email: Optional[str]) -> bool:
    return bool(email and EMAIL_RE.match(email.strip()))


def normalize_consent(records: Iterable[tuple[object, Optional[date]]]) -> Optional[bool]:
    """FR-107 동의 값 정리. 값이 서로 다르면 날짜가 가장 최근인 것을 따른다 (고객사 확인 대기).
    알 수 없는 값·값 없음은 None(동의 미확인) — 호출하는 쪽이 '미동의로 보고 확인 필요'로 다룬다.
    날짜가 같으면 거부를 따른다 (동의를 잘못 받아들이는 쪽이 더 위험)."""
    best: Optional[tuple[date, int, bool]] = None
    for value, when in records:
        v = CONSENT_VALUES.get(str(value).strip().lower()) if value is not None else None
        if v is None:
            continue
        key = (when or date.min, 0 if v else 1)
        if best is None or key > best[:2]:
            best = (key[0], key[1], v)
    return best[2] if best else None


@dataclass(frozen=True)
class Person:
    """판단에 필요한 사람 정보. 행사마다 한 줄."""
    attended: Optional[bool]
    consent: Optional[bool]            # True 동의 · False 미동의 · None 확인 안 됨
    email: Optional[str]
    has_question: bool = False


@dataclass(frozen=True)
class Facts:
    """사람 밖의 사실. 호출하는 쪽이 계산해서 넘긴다."""
    handed_off: bool = False           # 영업팀에 넘어감
    already_sent: bool = False
    past_deadline: bool = False        # 맞춤·답변은 행사 후 7일 (FR-070)
    answered_on_site: bool = False     # 현장에서 이미 답한 질문
    has_article: bool = True           # 정기 콘텐츠에 보낼 글이 있는가


@dataclass
class Decision:
    allowed: bool
    kind: str
    reason: Optional[str] = None       # reasons.py 의 공통 이름. 허용이면 None
    note: Optional[str] = None
    reroute: Optional[str] = None      # 이 종류는 아니지만 다른 종류로 가야 하는 경우 (예: 미동의 질문자 → answer)
    extra: list = field(default_factory=list)

    @property
    def text(self) -> str:
        return R.label(self.reason, self.note) if self.reason else ""


def _no(kind: str, reason: str, note: Optional[str] = None, reroute: Optional[str] = None) -> Decision:
    assert reason in R.REASONS_BY_KIND[kind], f"{kind} 에서는 '{reason}' 사유를 쓰지 않습니다"
    return Decision(False, kind, reason, note, reroute)


def decide(kind: str, p: Person, f: Facts = Facts(), *, handed_off_blocks_regular: bool = False,
           answer_enabled: bool = True) -> Decision:
    """이 사람에게 이 종류의 메일을 보내도 되는가. 사유는 FR-106 공통 이름.

    표 (메일 정책 v1.0):
      감사 thank_you   참석자 전원 (동의 무관)
      맞춤 custom      참석 + 동의
      답변 answer      참석 + 미동의 + 질문 있음 (현장에서 이미 답한 질문 제외)
      정기 콘텐츠 regular   동의자 (불참 동의자 포함)
      뉴스레터         동의자 (불참 동의자 포함)
      회신 답장 reply  예외 — 받은 메일에 답하는 것이라 참석·동의를 보지 않는다
    동의 미확인은 '미동의로 보고 확인 필요'(FR-107): 정기 콘텐츠·뉴스레터·맞춤은 막고, 질문이 있으면 답변 메일로 갈 수 있다.
    """
    if kind not in R.REASONS_BY_KIND:
        raise ValueError(f"알 수 없는 메일 종류: {kind}")
    if not valid_email(p.email):                      # FR-107 이메일 없음·형식 틀림 → 어떤 메일도 안 보냄
        return _no(kind, R.BAD_CONTACT)
    if kind == "reply":
        return Decision(True, kind)

    if kind == "thank_you":                           # FR-100 감사 메일은 동의와 상관없이 참석자 전원
        if p.attended is not True:
            return _no(kind, R.ABSENT)
        if f.already_sent:
            return _no(kind, R.ALREADY_SENT)
        return Decision(True, kind)

    if kind in ("regular", "newsletter"):             # FR-104 불참 동의자도 받는다
        if p.consent is None:
            return _no(kind, R.UNCONFIRMED, "미동의로 보고 확인 필요")
        if p.consent is False:
            return _no(kind, R.DECLINED)              # FR-103 미동의자 무관 콘텐츠 차단
        if kind == "regular":
            if f.handed_off and handed_off_blocks_regular:
                return _no(kind, R.HANDED_OFF)
            if not f.has_article:
                return _no(kind, R.NO_ARTICLE)
        return Decision(True, kind)

    # custom · answer: 개별 메일 — 불참자는 둘 다 안 받는다 (FR-104)
    if p.attended is not True:
        return _no(kind, R.ABSENT)
    if kind == "custom":
        if p.consent is None:
            return _no(kind, R.UNCONFIRMED, "미동의로 보고 확인 필요", reroute="answer" if p.has_question and answer_enabled else None)
        if p.consent is False:
            to_answer = p.has_question and answer_enabled
            return _no(kind, R.DECLINED, "질문 있음 → 답변 메일로 감" if to_answer else "질문 없음 → 감사 메일만" if not p.has_question
                       else "미동의자 질문 답변이 꺼져 있음 → 감사 메일만", reroute="answer" if to_answer else None)
    else:  # answer
        if p.consent is True:
            return Decision(False, kind, None, "수신 동의자는 맞춤 연락으로 안내", reroute="custom")
        if not p.has_question:                        # FR-103 질문 없는 미동의자는 감사 메일만
            return _no(kind, R.DECLINED, "질문 없음 → 감사 메일만")
        if not answer_enabled:                        # 연락 기준에서 '미동의자 질문 답변'을 끈 경우
            return _no(kind, R.DECLINED, "미동의자 질문 답변이 꺼져 있음 → 감사 메일만")
        if f.answered_on_site:
            return _no(kind, R.ANSWERED_ON_SITE)
    # 영업팀에 넘어간 고객은 여기서 제외하지 않는다 — '보류'라서 초안은 만들고 승인 단계에서 잡는다 (Facts.handed_off, R.HOLDS_BY_KIND)
    if f.already_sent:
        return _no(kind, R.ALREADY_SENT)
    if f.past_deadline:
        return _no(kind, R.PAST_DEADLINE)
    return Decision(True, kind)


def individual_kind(p: Person, answer_enabled: bool = True) -> Optional[str]:
    """참석자 한 명의 개별 메일(맞춤·답변) 종류. 한 행사에 한 통 (FR-073). 둘 다 아니면 감사 메일만."""
    if p.attended is not True or not valid_email(p.email):
        return None
    if p.consent is True:
        return "custom"
    return "answer" if p.has_question and answer_enabled else None


def recheck(kind: str, now: Person, facts: Facts = Facts()) -> Decision:
    """FR-108 보내기 직전 재확인. 초안 만들 때와 같은 판단을 지금 값으로 다시 한다.
    이미 보낸 초안은 호출 전에 걸러지므로 already_sent 는 보지 않는다."""
    return decide(kind, now, Facts(handed_off=facts.handed_off, past_deadline=facts.past_deadline,
                                   answered_on_site=facts.answered_on_site, has_article=facts.has_article))


def rule_table() -> list:
    """FR-099 화면(O-11 ④ 수신 동의 정책)에 보여 줄 메일 종류별 허용 규칙."""
    def row(kind, label, who, attended, consent, note):
        return {"kind": kind, "label": label, "who": who, "attended": attended, "consent": consent, "note": note,
                "reasons": list(R.REASONS_BY_KIND[kind]),
                "holds": [R.hold_label(h) for h in R.HOLDS_BY_KIND.get(kind, ())]}      # 제외가 아니라 보류로 다루는 사유
    return [
        row("thank_you", "감사 메일", "참석자 전원", "참석", "무관", "미동의자도 받음 (FR-100)"),
        row("custom", "맞춤 연락", "참석 + 수신 동의", "참석", "동의", "질문이 없어도 보냄"),
        row("answer", "답변 메일", "참석 + 수신 미동의 + 질문 있음", "참석", "미동의",
            "서비스 소개 없이 질문의 답 + 직접 관련 글 최대 1편 (FR-102·199)"),
        row("regular", "정기 콘텐츠", "수신 동의자 (불참 동의자 포함)", "무관", "동의", "고객사 확인 필요 (FR-104)"),
        row("newsletter", "뉴스레터", "수신 동의자 (불참 동의자 포함)", "무관", "동의", "고객사 확인 필요 (FR-104)"),
        row("reply", "회신 답장", "받은 메일에 답하는 경우", "무관", "무관", "예외 — 연락처만 확인"),
    ]
