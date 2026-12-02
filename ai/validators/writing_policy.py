"""글쓰기 기준·수신 동의 정책 검사 (FR-086~095, FR-099·101~103 문안 측면, FR-199·200).

생성된 초안이든 담당자가 고친 초안이든 저장할 때마다 이 검사를 돌린다.
- error: 승인 전에 반드시 고쳐야 하는 위반
- warn : 담당자가 확인하면 되는 항목
자동으로 고쳐도 의미가 바뀌지 않는 것(제품명 표기)만 autofix 한다.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal, Optional

REF = Path(__file__).resolve().parents[2] / "data" / "reference" / "writing_policy.json"
POLICY = json.loads(REF.read_text(encoding="utf-8"))

EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U0001F900-\U0001F9FF]")
AMOUNT = re.compile(r"\d[\d,\.]*\s*(?:천|만|억)?\s*(?:천|만|억)?\s*원")
QUOTED = re.compile(r"「[^」]*」|\"[^\"]*\"|“[^”]*”")
URL = re.compile(r"https?://\S+")
NEEDS_ANSWER_MARK = "[담당자 답변 필요]"

MailKind = Literal["thank_you", "custom", "answer", "regular", "newsletter", "other"]


@dataclass
class Violation:
    rule: str
    fr: str
    severity: Literal["error", "warn"]
    message: str
    excerpt: str = ""
    fix: Optional[str] = None


@dataclass
class PolicyReport:
    passed: bool
    errors: int
    warnings: int
    violations: list[Violation] = field(default_factory=list)
    fixed_body: Optional[str] = None
    fixed_subject: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


def _sentences(body: str) -> list[str]:
    text = URL.sub("", QUOTED.sub("", body))
    parts = re.split(r"(?<=[\.\?\!])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]


def _paragraphs(body: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]


def check(subject: str, body: str, *, kind: MailKind = "other", marketing_consent: Optional[bool] = True,
          recipient_company: Optional[str] = None, other_companies: Optional[list[str]] = None,
          known_title: bool = True, autofix: bool = True) -> PolicyReport:
    v: list[Violation] = []
    full = f"{subject}\n{body}"
    fixed_body, fixed_subject = body, subject

    # FR-090 공식 서비스명
    for wrong, right in POLICY["product_names"]["replace"].items():
        if wrong in full:
            v.append(Violation("공식 서비스명", "FR-090", "error", f"'{wrong}' 대신 '{right}'로 씁니다", wrong, right))
            if autofix:
                fixed_body = fixed_body.replace(wrong, right)
                fixed_subject = fixed_subject.replace(wrong, right)

    # FR-091 과장 / FR-092 재촉
    for w in POLICY["exaggeration"]:
        if w in full:
            v.append(Violation("과장 표현", "FR-091", "error", f"근거 없는 평가 표현 '{w}'", w))
    for w in POLICY["urgency"]:
        if w in full:
            v.append(Violation("재촉 표현", "FR-092", "error", f"재촉 표현 '{w}'", w))

    # FR-094 느낌표·이모지
    if full.count("!") >= 2:
        v.append(Violation("느낌표", "FR-094", "error", f"느낌표 {full.count('!')}개 (두 개 이상 금지)", "!"))
    if EMOJI.search(full):
        v.append(Violation("이모지", "FR-094", "error", "이모지 사용", EMOJI.search(full).group(0)))

    # FR-093 고객사 정보: 다른 회사 이름, 계약 금액 (발행 글 제목 「」 안은 제외)
    unquoted = QUOTED.sub("", full)
    for c in other_companies or []:
        if c and c != recipient_company and len(c) >= 2 and c in unquoted:
            v.append(Violation("고객사 정보", "FR-093", "error", f"공개 동의가 확인되지 않은 회사명 '{c}'", c))
    m = AMOUNT.search(unquoted)
    if m:
        v.append(Violation("고객사 정보", "FR-093", "warn", "금액 표기 — 계약 금액이면 삭제", m.group(0)))

    # FR-086 합니다체
    for s in _sentences(body):
        core = s.rstrip(".?! ")
        if core.endswith(tuple(POLICY["allowed_polite_endings"])):
            continue
        if core.endswith("요") or core.endswith(tuple(POLICY["haeyo_endings"])):
            v.append(Violation("공식 문체", "FR-086", "error", "해요체 문장 → 합니다체로", s[:40]))
        elif core.endswith("다") and not core.endswith("니다"):
            v.append(Violation("공식 문체", "FR-086", "error", "반말·평서체 문장 → 합니다체로", s[:40]))

    paras = _paragraphs(body)
    # FR-087 호칭: 첫 줄에 '님'
    first = paras[0].splitlines()[0] if paras else ""
    if "님" not in first:
        v.append(Violation("수신자 호칭", "FR-087", "error", "첫 줄에 직함 또는 '담당자님' 호칭이 없음", first[:30]))
    elif not known_title and POLICY["salutation_fallback"] not in first:
        v.append(Violation("수신자 호칭", "FR-087", "warn", "직함을 모르면 '담당자님'으로 부릅니다", first[:30]))

    # FR-088 목적: 첫 두 문단 안에 연락 이유 한 문장
    head = " ".join(paras[:2])
    if not any(c in head for c in POLICY["purpose_cues"]):
        v.append(Violation("연락 목적", "FR-088", "warn", "첫 문단에 이 연락을 드리는 이유가 보이지 않음", head[:40]))

    # FR-089 요청 하나 (FR-200: 다음 할 일은 '이 메일에 답장해 주세요' 하나)
    reqs = [s for s in _sentences(body) if any(p in s for p in POLICY["request_patterns"])]
    if len(reqs) > 1:
        v.append(Violation("요청 사항", "FR-089", "error", f"요청이 {len(reqs)}개 — 메일 한 통에 하나만", " / ".join(r[:20] for r in reqs)))
    if kind in ("custom", "answer") and reqs and not any("답장" in r for r in reqs):
        v.append(Violation("다음 할 일", "FR-200", "warn", "맞춤 연락의 다음 할 일은 '이 메일에 답장해 주세요'로 통일", reqs[0][:30]))

    # FR-053·197 담당자 답변 미작성
    if NEEDS_ANSWER_MARK in body:
        v.append(Violation("담당자 답변 필요", "FR-053", "error", "답변 근거가 없어 담당자 답변을 채워야 함", NEEDS_ANSWER_MARK))

    # 수신 동의 (FR-099·101~103·199)
    products = POLICY["product_names"]["official"]
    if marketing_consent is False:
        if kind in ("regular", "newsletter"):
            v.append(Violation("수신 동의", "FR-099", "error", "마케팅 수신 미동의자에게 정기 콘텐츠 발송 불가"))
        if kind in ("custom", "answer"):
            hit = [p for p in products if p in full]
            if hit:
                v.append(Violation("수신 동의", "FR-199", "error", "미동의자 답변 메일에는 서비스 소개를 넣지 않음", ", ".join(hit)))
            if len(set(URL.findall(body))) > 1:
                v.append(Violation("수신 동의", "FR-102", "error", "미동의자에게는 직접 관련 글 최대 1편"))

    errors = sum(1 for x in v if x.severity == "error")
    return PolicyReport(passed=errors == 0, errors=errors, warnings=len(v) - errors, violations=v,
                        fixed_body=fixed_body if fixed_body != body else None,
                        fixed_subject=fixed_subject if fixed_subject != subject else None)
