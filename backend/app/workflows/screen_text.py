"""화면으로 내보내는 글에서 요구사항 번호 괄호를 뺀다. C 파트(한지원)

DB에 이미 저장된 초안 이유(예: "담당자 답변 필요 (FR-053·197)")는 그대로 두고, API가 내보낼 때만 지운다.
영업 인계(PR #62)의 FR_TAG 와 같은 생각이다.
  "… (FR-060) — 승인되면 …"      → "… — 승인되면 …"
  "… (FR-063, 정책 §6)"          → "… (정책 §6)"
  "기한 지남 (…, FR-070)"        → "기한 지남 (…)"
"""
import re
from typing import Iterable, Optional

_NUM = r"FR-\d+(?:\s*[·~,]\s*(?:FR-)?\d+)*"
_ONLY = re.compile(rf"\s*\(\s*{_NUM}\s*\)")              # (FR-060) · (FR-053·197)
_FIRST = re.compile(rf"\(\s*{_NUM}\s*,\s*")              # (FR-063, 정책 §6) → (정책 §6)
_LAST = re.compile(rf"\s*,\s*{_NUM}\s*\)")               # (…, FR-070) → (…)


def clean(text: Optional[str]) -> Optional[str]:
    if not text or "FR-" not in text:
        return text
    return _LAST.sub(")", _FIRST.sub("(", _ONLY.sub("", text)))


def clean_all(items: Optional[Iterable[str]]) -> list[str]:
    return [clean(str(x)) for x in (items or [])]
