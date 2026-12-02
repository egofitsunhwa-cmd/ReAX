"""메일 초안 작성기 — 감사 메일 · 맞춤 연락 · 격주 정기 콘텐츠.

요구사항
- 감사 메일 FR-057·058·060·061·198 / 맞춤 연락 FR-064~068·072·199·200 / 정기 콘텐츠 FR-076·078·080·082·084·203
- 글쓰기 기준 FR-086~094 (writing_policy 로 검사), 근거 기반 답변 FR-052~055, 답변 모음 FR-195·196
- 발신 명의 FR-074: 감사·맞춤은 마케팅본부장

개인정보 (NFR-004·006)
- 초안 본문은 {{호칭}} {{발신자}} 같은 토큰으로 저장한다. 이름·직함은 render() 에서만 결합한다.
- LLM 다듬기(polish)를 켜도 LLM에는 토큰이 들어간 본문만 간다.

기본은 고정 문안(템플릿)이라 LLM 없이 동작한다. polish 는 선택 사항이다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Optional

from ai.validators.writing_policy import NEEDS_ANSWER_MARK, POLICY, PolicyReport, check

SENDER_TITLE = POLICY["sender_title"]
TOKEN = re.compile(r"\{\{[^}]+\}\}")
DraftStatus = Literal["ready", "needs_answer", "blocked", "excluded"]


@dataclass
class EventInfo:
    event_id: str
    name: str
    event_date: date
    materials_url: Optional[str] = None
    survey_url: Optional[str] = None


@dataclass
class Recipient:
    participant_id: str
    name: str
    job_title: Optional[str]
    company: str
    email: str
    marketing_consent: Optional[bool]
    attended: Optional[bool] = True
    previous_events: list[str] = field(default_factory=list)   # 이번 행사 전에 참석한 행사명


@dataclass
class ArticleRef:
    article_id: str
    title: str
    url: str
    topic: str
    channel: str = ""
    published_at: Optional[date] = None


@dataclass
class ApprovedAnswer:
    text: str
    article: Optional[ArticleRef] = None
    field_answer_by: Optional[str] = None      # 행사장에서 이미 답한 사람 (FR-196)


@dataclass
class DraftContent:
    kind: Literal["thank_you", "custom", "answer", "regular", "newsletter"]
    subject: str
    body: str                                  # 토큰 상태
    status: DraftStatus
    reasons: list[str] = field(default_factory=list)
    article_ids: list[str] = field(default_factory=list)
    personalization: list[str] = field(default_factory=list)
    policy: Optional[dict] = None


def josa(word: str, pair: str) -> str:
    """받침에 맞는 조사 ('을/를', '이/가', '은/는', '과/와'). 「」·따옴표는 건너뛰고 마지막 글자로 판단."""
    with_b, without_b = pair.split("/")
    core = word.rstrip("」”\"' )")
    ch = core[-1] if core else ""
    if "가" <= ch <= "힣":
        return word + (with_b if (ord(ch) - 0xAC00) % 28 else without_b)
    if ch.isdigit():
        return word + (with_b if ch in "013678" else without_b)
    return word + with_b


def kdate(d: date) -> str:
    return f"{d.month}월 {d.day}일"


def salutation(r: Recipient) -> str:
    """FR-087: 직함을 알면 직함, 모르면 담당자님."""
    name = (r.name or "").strip()
    if r.job_title:
        return f"{name} {r.job_title}님".strip()
    return f"{name} {POLICY['salutation_fallback']}".strip()


def render(text: str, r: Recipient, sender_name: str) -> str:
    """토큰 → 실제 값 (미리보기·발송 직전에만 호출, NFR-006)."""
    return (text.replace("{{호칭}}", salutation(r)).replace("{{이름}}", r.name)
            .replace("{{회사}}", r.company).replace("{{발신자}}", sender_name))


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CONTACT_REASON = "연락처 확인 필요: 이메일이 없거나 형식이 올바르지 않아 보낼 수 없음 (메일 정책 §2)"


def valid_email(email: Optional[str]) -> bool:
    return bool(email and EMAIL_RE.match(email.strip()))


def _policy(d: DraftContent, r: Recipient, sender_name: str, other_companies: list[str]) -> DraftContent:
    rep: PolicyReport = check(render(d.subject, r, sender_name), render(d.body, r, sender_name), kind=d.kind,
                              marketing_consent=r.marketing_consent, recipient_company=r.company,
                              other_companies=other_companies, known_title=bool(r.job_title))
    d.policy = rep.to_dict()
    if d.status != "excluded" and not valid_email(r.email):
        d.status = "blocked"
        d.reasons.append(CONTACT_REASON)
    if not rep.passed and d.status == "ready":
        d.status = "blocked"
        d.reasons.append("글쓰기 기준 위반: " + ", ".join(sorted({x.rule for x in rep.violations if x.severity == 'error'})))
    return d


def _join(*paras: Optional[str]) -> str:
    return "\n\n".join(p for p in paras if p)


def _greeting(sender: bool = True) -> str:
    return "{{호칭}}, 안녕하십니까. " + (f"{SENDER_TITLE} {{{{발신자}}}}입니다." if sender else "이음러닝입니다.")


def _closing(sender: bool = True) -> str:
    return f"{SENDER_TITLE} {{{{발신자}}}} 드림" if sender else "이음러닝 드림"


# ---------------------------------------------------------------- 감사 메일
def write_thank_you(ev: EventInfo, r: Recipient, sender_name: str, other_companies: list[str] = (),
                    materials_approved: bool = False) -> DraftContent:
    """감사 메일 (FR-057~061). 발표 자료 링크는 강사가 공유를 승인한 행사에서만 넣는다 (FR-060)."""
    if r.attended is not True:
        return DraftContent("thank_you", "", "", "excluded", ["불참 (FR-058)"])
    body = _join(
        _greeting(),
        f"{ev.name}에 참석해 주셔서 감사 인사를 드리고자 연락드립니다."
        + (f" 지난 {r.previous_events[-1]}에 이어 이번 행사에도 참석해 주셔서 감사합니다." if r.previous_events else ""),
        *(["발표 자료는 아래 링크에서 내려받으실 수 있습니다.\n발표 자료: " + (ev.materials_url or "(발표 자료 링크 없음)")]
          if materials_approved else []),
        "더 나은 행사를 준비할 수 있도록 3분 정도 걸리는 만족도 설문에 참여해 주시기 바랍니다.\n만족도 설문: "
        + (ev.survey_url or "(설문 링크 없음)"),
        "감사합니다.",
        _closing(),
    )
    d = DraftContent("thank_you", f"[이음러닝] {ev.name}에 참석해 주셔서 감사합니다", body, "ready",
                     personalization=["직함 호칭"] + (["재참석 안내"] if r.previous_events else []))
    if not materials_approved:
        d.reasons.append("발표 자료 링크 제외: 강사의 공유 승인 전 (FR-060) — 승인되면 초안을 다시 만든다")
    checked = (("발표 자료", ev.materials_url),) if materials_approved else ()
    missing = [n for n, u in (*checked, ("만족도 설문", ev.survey_url)) if not u]
    if missing:
        d.status = "blocked"
        d.reasons.append(f"{'·'.join(missing)} 링크가 비어 있어 승인할 수 없음 (FR-198)")
    return _policy(d, r, sender_name, list(other_companies))


# ---------------------------------------------------------------- 맞춤 연락
PRODUCT_BY_TOPIC = {
    "임직원 AI 역량 진단": "이음 진단으로 부서별 활용 수준을 먼저 확인하는 방법",
    "교육 효과 측정": "이음 진단으로 교육 전후 변화를 확인하는 방법",
    "직무별 AI 교육 과정": "이음 캠프(집합 교육)와 이음 패스(온라인 과정)의 구성",
}
DEFAULT_PRODUCT = "이음 진단으로 현재 활용 수준을 먼저 확인하는 방법"


def write_custom(ev: EventInfo, r: Recipient, *, question: Optional[str], topic: Optional[str],
                 recommendation: Optional[ArticleRef], answer_status: str, adoption_level: str,
                 approved_answer: Optional[ApprovedAnswer], sender_name: str,
                 other_companies: list[str] = ()) -> DraftContent:
    if r.attended is not True:
        return DraftContent("custom", "", "", "excluded", ["불참"])
    consent = r.marketing_consent is True
    if not consent:                                              # 미동의 질문자는 별도 답변 메일(write_answer), 질문 없는 미동의자는 감사 메일만
        return DraftContent("custom", "", "", "excluded",
                            ["동의 미확인 (미동의로 보고 확인 필요, FR-107)" if r.marketing_consent is None else
                             "수신 미동의 (질문 있음 → 답변 메일로 감, FR-199)" if question else
                             "수신 미동의 (질문 없음 → 감사 메일만, FR-199)"])

    pers, reasons, status = ["직함 호칭"], [], "ready"
    used: Optional[ArticleRef] = None
    paras: list[Optional[str]] = [_greeting()]

    if question:
        paras.append(f"{ev.name}에서 남겨 주신 질문에 답변을 드리고자 연락드립니다.")
        subject = f"[이음러닝] {ev.name}에서 남겨 주신 질문에 답변드립니다"
    elif recommendation:
        paras.append(f"{ev.name}에 참석해 주셔서, 관심 주제와 관련된 자료를 보내 드리고자 연락드립니다.")
        subject = f"[이음러닝] {ev.name} 관련 자료를 보내 드립니다"
    else:                                                        # 정책 §3.2 맞는 글이 없으면 글 없이 보낸다
        paras.append(f"{ev.name}에 참석해 주셔서 감사 인사와 함께 후속 안내를 드리고자 연락드립니다.")
        subject = f"[이음러닝] {ev.name}에 참석해 주셔서 감사합니다"

    if r.previous_events:                                        # FR-072 재참석 한 문장
        paras.append(f"지난 {r.previous_events[-1]}에 이어 이번 행사에도 참석해 주셔서 감사합니다.")
        pers.append("재참석 언급")

    if question:
        paras.append(f"남겨 주신 질문\n“{question}”")
        pers.append("질문 인용")
        if approved_answer:                                      # FR-195·196 답변 모음
            lead = (f"행사장에서 {josa(approved_answer.field_answer_by, '이/가')} 말씀드린 내용을 정리해 드립니다.\n"
                    if approved_answer.field_answer_by else "")
            paras.append(lead + approved_answer.text)
            used = approved_answer.article or None
            if used:
                paras.append(f"관련 글: 「{used.title}」\n{used.url}")
        elif recommendation and answer_status == "글로 안내 가능":   # FR-052 근거 = 발행 글
            used = recommendation
            paras.append(f"이 질문은 「{used.title}」에서 자세히 다루고 있습니다.\n{used.url}")
        else:                                                    # FR-053 근거 없음
            status = "needs_answer"
            reasons.append("답변 근거가 없어 담당자 답변 필요 (FR-053·197)")
            paras.append(f"{NEEDS_ANSWER_MARK} 확인된 근거가 없어 담당자가 이 자리에 답변을 작성해야 합니다.")
            if recommendation and consent:                       # FR-054 참고 글 (미동의자는 생략, FR-102)
                used = recommendation
                paras.append(f"직접적인 답은 아니지만 참고가 될 만한 글로 {josa('「' + used.title + '」', '을/를')} 함께 보내 드립니다.\n{used.url}")
    elif recommendation:
        used = recommendation
        paras.append(f"{topic or recommendation.topic}에 관심을 두고 계실 것 같아 {josa('「' + used.title + '」', '을/를')} 보내 드립니다.\n{used.url}")
    else:
        pers.append("글 없이 안내")

    if consent and adoption_level in ("strong", "planning"):    # FR-067 도입 검토자 안내 (동의자만)
        paras.append("사내 AI 교육이나 진단 도입을 검토하고 계신다면, "
                     f"{PRODUCT_BY_TOPIC.get(topic or '', DEFAULT_PRODUCT)}도 안내해 드릴 수 있습니다.")
        pers.append("도입 검토 안내")
    if topic:
        pers.append(f"관심사: {topic}")

    paras += ["더 궁금하신 점은 이 메일에 답장해 주세요.", _closing()]   # FR-200
    d = DraftContent("custom", subject, _join(*paras), status, reasons,
                     [used.article_id] if used else [], pers)
    return _policy(d, r, sender_name, list(other_companies))


# ---------------------------------------------------------------- 답변 메일 (미동의 질문자, 정책 §2·3.3)
def write_answer(ev: EventInfo, r: Recipient, *, question: str, approved_answer: Optional[ApprovedAnswer],
                 sender_name: str, other_companies: list[str] = ()) -> DraftContent:
    """수신 미동의 참가자가 남긴 질문에 대한 답변 메일. 서비스 소개·관련 글 추천 없이 질문에 대한 답만 쓴다 (FR-099·102·199).
    행사장에서 이미 답한 질문은 보내지 않는다."""
    if r.attended is not True:
        return DraftContent("answer", "", "", "excluded", ["불참"])
    if r.marketing_consent is True:
        return DraftContent("answer", "", "", "excluded", ["수신 동의자는 맞춤 연락으로 안내"])
    if approved_answer and approved_answer.field_answer_by:
        return DraftContent("answer", "", "", "excluded",
                            [f"현장에서 이미 답함 ({approved_answer.field_answer_by}이(가) 행사장에서 이미 답한 질문, 정책 §3.3)"])
    paras: list[Optional[str]] = [_greeting(), f"{ev.name}에서 남겨 주신 질문에 답변을 드리고자 연락드립니다."]
    pers, reasons, status = ["직함 호칭", "질문 인용"], [], "ready"
    if r.previous_events:
        paras.append(f"지난 {r.previous_events[-1]}에 이어 이번 행사에도 참석해 주셔서 감사합니다.")
        pers.append("재참석 언급")
    paras.append(f"남겨 주신 질문\n“{question}”")
    used: Optional[ArticleRef] = None
    if approved_answer:
        paras.append(approved_answer.text)
        used = approved_answer.article                           # 질문에 직접 답하는 글만 (최대 1편)
        if used:
            paras.append(f"관련 글: 「{used.title}」\n{used.url}")
    else:
        status = "needs_answer"
        reasons.append("답변 근거가 없어 담당자 답변 필요 (FR-053·197)")
        paras.append(f"{NEEDS_ANSWER_MARK} 확인된 근거가 없어 담당자가 이 자리에 답변을 작성해야 합니다.")
    paras += ["더 궁금하신 점은 이 메일에 답장해 주세요.", _closing()]
    d = DraftContent("answer", f"[이음러닝] {ev.name}에서 남겨 주신 질문에 답변드립니다", _join(*paras), status, reasons,
                     [used.article_id] if used else [], pers)
    return _policy(d, r, sender_name, list(other_companies))


# ---------------------------------------------------------------- 정기 콘텐츠 (격주)
def write_regular(issue_date: date, r: Recipient, articles: list[ArticleRef], *, next_event: Optional[EventInfo] = None,
                  other_companies: list[str] = (), monthly: list[ArticleRef] = ()) -> DraftContent:
    """articles 는 서비스 계층이 고른 후보 (관심사 일치·발행 기간·이미 보낸 글 제외·행사 후기 대상 확인 완료)."""
    if r.marketing_consent is not True:
        return DraftContent("regular", "", "", "excluded", ["동의 미확인 (미동의로 보고 확인 필요, FR-107)" if r.marketing_consent is None else "수신 미동의 (FR-099)"])
    picked = articles[:3]                                        # FR-203 최대 3편
    if not picked:
        return DraftContent("regular", "", "", "excluded", ["관련 글 없음 (이번 회차에 맞는 글이 없어 회차 제외, FR-080)"])
    items = []
    for i, a in enumerate(picked, start=1):
        meta = " · ".join(x for x in (a.topic, a.channel, a.published_at.isoformat() if a.published_at else "") if x)
        items.append(f"{i}. 「{a.title}」\n   {meta}\n   {a.url}")
    paras = [
        _greeting(sender=False),
        "관심 가지실 만한 최근 2주간의 글을 정리해 보내 드립니다.",
        "\n".join(items),
        ("이번 달 뉴스레터에 담은 글도 함께 정리해 드립니다.\n" + "\n".join(
            f"- 「{a.title}」 {a.url}" for a in monthly) if monthly else None),   # 같은 날 뉴스레터는 한 통으로 합침 (정책 §3.6)
        (f"다음 행사 안내: {next_event.name} ({kdate(next_event.event_date)})" if next_event else None),  # FR-084
        "이 메일은 마케팅 수신에 동의하신 분께 보내 드립니다. 수신을 원하지 않으시면 이 메일에 답장해 주세요.",
        _closing(sender=False),
    ]
    d = DraftContent("regular", f"[이음러닝] {kdate(issue_date)} 콘텐츠 레터 · {picked[0].topic}", _join(*paras), "ready",
                     article_ids=[a.article_id for a in picked],
                     personalization=["관심사별 글 선택"] + (["다음 행사 안내"] if next_event else [])
                     + (["뉴스레터 합침"] if monthly else []))
    return _policy(d, r, "이음러닝", list(other_companies))


# ---------------------------------------------------------------- 뉴스레터 (월 1회, 정책 §3.5)
def write_newsletter(issue_date: date, r: Recipient, articles: list[ArticleRef], *, other_companies: list[str] = ()) -> DraftContent:
    """모두 같은 내용. 구독자 또는 수신 동의자만 받는다. 맞는 글이 한 편도 없으면 보내지 않는다."""
    if r.marketing_consent is not True:
        return DraftContent("newsletter", "", "", "excluded", ["동의 미확인 (미동의로 보고 확인 필요, FR-107)" if r.marketing_consent is None else "수신 미동의 (FR-099)"])
    if not articles:
        return DraftContent("newsletter", "", "", "excluded", ["지난달 발행된 글이 없어 이번 호 제외"])
    items = "\n".join(f"{i}. 「{a.title}」\n   {a.url}" for i, a in enumerate(articles, start=1))
    paras = [_greeting(sender=False), f"{issue_date.month}월 이음러닝 뉴스레터로 지난달에 발행한 글을 정리해 보내 드립니다.", items,
             "이 메일은 뉴스레터 구독 또는 마케팅 수신에 동의하신 분께 보내 드립니다. 수신을 원하지 않으시면 이 메일에 답장해 주세요.",
             _closing(sender=False)]
    d = DraftContent("newsletter", f"[이음러닝] {issue_date.month}월 뉴스레터", _join(*paras), "ready",
                     article_ids=[a.article_id for a in articles], personalization=["모두 같은 내용"])
    return _policy(d, r, "이음러닝", list(other_companies))


# ---------------------------------------------------------------- LLM 다듬기 (선택)
POLISH_SYSTEM = (
    "당신은 B2B 교육 회사의 메일 문안 편집자입니다. 주어진 초안의 문장을 자연스럽게 다듬되 다음을 반드시 지킵니다. "
    "합니다체 유지. {{...}} 토큰, URL, 「」 안의 글 제목, 따옴표 안 질문은 글자 하나도 바꾸지 않습니다. "
    "새로운 사실·수치·회사명·서비스를 추가하지 않습니다. 요청 문장은 하나만 둡니다. 느낌표·이모지를 쓰지 않습니다. "
    "[담당자 답변 필요] 표시는 그대로 둡니다. 다듬은 본문만 출력합니다."
)


def polish(d: DraftContent, r: Recipient, sender_name: str, llm, other_companies: list[str] = ()) -> DraftContent:
    """LLM으로 문장만 다듬고, 보존 항목이 바뀌거나 정책 위반이 생기면 원래 초안을 유지한다."""
    if not llm or not getattr(llm, "available", False) or d.status == "excluded":
        return d
    out = llm.call_tool(POLISH_SYSTEM, d.body, {
        "name": "polished", "description": "다듬은 본문",
        "input_schema": {"type": "object", "properties": {"body": {"type": "string"}}, "required": ["body"]}})
    new = (out or {}).get("body")
    if not new:
        return d
    keep = lambda s: sorted(TOKEN.findall(s) + re.findall(r"https?://\S+", s) + re.findall(r"「[^」]*」", s))  # noqa: E731
    if keep(new) != keep(d.body) or (NEEDS_ANSWER_MARK in d.body) != (NEEDS_ANSWER_MARK in new):
        d.reasons.append("LLM 다듬기 결과가 보존 항목을 바꿔 원문 유지")
        return d
    cand = DraftContent(d.kind, d.subject, new, d.status, list(d.reasons), d.article_ids, d.personalization)
    cand = _policy(cand, r, sender_name, list(other_companies))
    return cand if cand.policy["passed"] or not d.policy["passed"] else d
