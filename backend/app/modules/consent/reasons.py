"""발송 제외 사유 공통 이름 (FR-106).

감사·맞춤·답변·정기 콘텐츠·뉴스레터 어느 코드에서든 '왜 안 보내는지'를 이 이름 그대로 적는다.
메일 종류별로 쓸 수 있는 사유가 정해져 있어, 화면은 종류별 해당 사유만 보여 준다.
"""
from __future__ import annotations

from typing import Optional

ABSENT = "불참"
DECLINED = "수신 미동의"
UNCONFIRMED = "동의 미확인"
BAD_CONTACT = "연락처 확인 필요"
HANDED_OFF = "영업팀에 넘어감"
ALREADY_SENT = "이미 보냄"
NO_ARTICLE = "관련 글 없음"
PAST_DEADLINE = "기한 지남"
ANSWERED_ON_SITE = "현장에서 이미 답함"

ALL_REASONS = (ABSENT, DECLINED, UNCONFIRMED, BAD_CONTACT, HANDED_OFF, ALREADY_SENT, NO_ARTICLE, PAST_DEADLINE,
               ANSWERED_ON_SITE)

# 메일 종류 -> 쓸 수 있는 사유 (FR-106 ②). reply(회신 답장)는 받은 메일에 답하는 것이라 연락처 외에는 막지 않는다.
REASONS_BY_KIND: dict[str, tuple[str, ...]] = {
    "thank_you": (ABSENT, BAD_CONTACT, ALREADY_SENT),
    "custom": (ABSENT, DECLINED, UNCONFIRMED, BAD_CONTACT, ALREADY_SENT, PAST_DEADLINE),
    "answer": (ABSENT, DECLINED, BAD_CONTACT, ALREADY_SENT, PAST_DEADLINE, ANSWERED_ON_SITE),
    "regular": (DECLINED, UNCONFIRMED, BAD_CONTACT, NO_ARTICLE, HANDED_OFF),
    "newsletter": (DECLINED, UNCONFIRMED, BAD_CONTACT),
    "reply": (BAD_CONTACT,),
}


# 제외가 아니라 '보류'로 다루는 사유. 초안은 평소처럼 만들고 승인 단계에서 잡히며, 본부장이 한 통씩 풀어 보낼 수 있다.
# 영업팀에 넘어간 고객(사람 × 그 행사)의 맞춤·답변 메일. 감사·정기 콘텐츠·뉴스레터는 계속 보낸다.
HOLDS_BY_KIND: dict[str, tuple[str, ...]] = {
    "custom": (HANDED_OFF,),
    "answer": (HANDED_OFF,),
}
HOLD_PREFIX = "보류"


def hold_label(reason: str) -> str:
    """화면에 보이는 보류 문구. 승인 쪽과 같은 모양: '보류 · 영업팀에 넘어감'."""
    return f"{HOLD_PREFIX} · {reason}"


def label(reason: str, note: Optional[str] = None) -> str:
    """화면·초안 reasons 에 적는 한 줄. 사유 이름 뒤에 괄호로 보충 설명."""
    return f"{reason} ({note})" if note else reason
