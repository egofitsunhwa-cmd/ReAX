"""수신 동의 발송 판단 규칙 (FR-099~104·106·107·108·199). DB 없이 값만으로 검사한다."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]

from app.modules.consent import reasons as R  # noqa: E402
from app.modules.consent.rules import (Facts, Person, decide, individual_kind, normalize_consent, recheck,  # noqa: E402
                                       rule_table)

OK = "kim@example.com"


def P(attended=True, consent=True, email=OK, q=False):
    return Person(attended=attended, consent=consent, email=email, has_question=q)


# --- FR-099 메일 종류 × 참석 × 동의 × 질문 표 ---------------------------------
@pytest.mark.parametrize("kind,person,allowed", [
    ("thank_you", P(True, True), True), ("thank_you", P(True, False), True), ("thank_you", P(True, None), True),
    ("thank_you", P(False, True), False),
    ("custom", P(True, True), True), ("custom", P(True, True, q=True), True),
    ("custom", P(True, False), False), ("custom", P(True, None), False), ("custom", P(False, True), False),
    ("answer", P(True, False, q=True), True), ("answer", P(True, False), False),
    ("answer", P(True, True, q=True), False), ("answer", P(False, False, q=True), False),
    ("regular", P(True, True), True), ("regular", P(False, True), True),            # FR-104 불참 동의자도 받음
    ("regular", P(True, False), False), ("regular", P(True, None), False),
    ("newsletter", P(False, True), True), ("newsletter", P(True, False), False),
    ("reply", P(False, False), True),                                              # 회신 답장은 예외
])
def test_policy_table(kind, person, allowed):
    assert decide(kind, person).allowed is allowed


# --- FR-100 감사 메일은 동의와 무관 / FR-103 미동의자에게 무관 콘텐츠 차단 --------------
def test_decliner_without_question_gets_thank_you_only():
    p = P(True, False)
    assert decide("thank_you", p).allowed
    for kind in ("custom", "answer", "regular", "newsletter"):
        d = decide(kind, p)
        assert not d.allowed and d.reason == R.DECLINED
    assert "질문 없음" in decide("custom", p).text                                   # 제외 목록에 "수신 미동의 (질문 없음)"
    assert individual_kind(p) is None


def test_decliner_with_question_is_rerouted_to_answer():
    p = P(True, False, q=True)
    d = decide("custom", p)
    assert not d.allowed and d.reason == R.DECLINED and d.reroute == "answer" and "답변 메일로 감" in d.text
    assert individual_kind(p) == "answer" and individual_kind(P(True, True, q=True)) == "custom"
    assert decide("answer", P(True, True, q=True)).reroute == "custom"             # 동의자는 맞춤 연락으로


# --- FR-104 불참자 차단 (과제 확인용 테스트) -----------------------------------
def test_absentee_gets_no_thank_you_custom_or_answer_but_consenting_absentee_gets_regular_and_newsletter():
    for kind in ("thank_you", "custom", "answer"):
        d = decide(kind, P(False, True, q=True))
        assert not d.allowed and d.reason == R.ABSENT
    assert decide("regular", P(False, True)).allowed and decide("newsletter", P(False, True)).allowed
    assert individual_kind(P(False, True)) is None


# --- FR-107 동의 미확인 · 연락처 확인 ---------------------------------------
def test_unknown_consent_is_held_for_confirmation():
    for kind in ("custom", "regular", "newsletter"):
        d = decide(kind, P(True, None))
        assert not d.allowed and d.reason == R.UNCONFIRMED and "확인 필요" in d.text
    assert decide("thank_you", P(True, None)).allowed                               # 감사 메일은 그대로


@pytest.mark.parametrize("email", [None, "", "  ", "no-at-sign", "a@b", "a b@c.com"])
def test_bad_email_blocks_every_kind(email):
    for kind in R.REASONS_BY_KIND:
        d = decide(kind, P(True, True, email=email))
        assert not d.allowed and d.reason == R.BAD_CONTACT


def test_normalize_consent_latest_date_wins():
    assert normalize_consent([("opted_in", date(2026, 1, 1)), ("opted_out", date(2026, 3, 1))]) is False
    assert normalize_consent([("opted_out", date(2026, 1, 1)), ("opted_in", date(2026, 3, 1))]) is True
    assert normalize_consent([("opted_in", date(2026, 5, 1)), ("opted_out", date(2026, 5, 1))]) is False   # 같은 날은 거부
    assert normalize_consent([("maybe", date(2026, 1, 1)), (None, None)]) is None
    assert normalize_consent([("opted_in", date(2026, 1, 1)), ("??", date(2026, 9, 1))]) is True            # 알 수 없는 값은 건너뜀
    assert normalize_consent([]) is None


# --- FR-106 사유는 공통 이름 9개, 종류별 해당 사유만 -----------------------------
def test_reason_names_are_the_common_nine_and_scoped_by_kind():
    assert len(R.ALL_REASONS) == 9 and len(set(R.ALL_REASONS)) == 9
    for used in R.REASONS_BY_KIND.values():
        assert set(used) <= set(R.ALL_REASONS)
    cases = [("thank_you", P(True), Facts(already_sent=True), R.ALREADY_SENT),
             ("custom", P(True), Facts(past_deadline=True), R.PAST_DEADLINE),
             ("answer", P(True, False, q=True), Facts(answered_on_site=True), R.ANSWERED_ON_SITE),
             ("regular", P(True), Facts(has_article=False), R.NO_ARTICLE)]
    for kind, person, facts, reason in cases:
        d = decide(kind, person, facts)
        assert not d.allowed and d.reason == reason and reason in R.REASONS_BY_KIND[kind]
    assert decide("custom", P(True), Facts(handed_off=True)).allowed                 # 영업팀에 넘어간 고객은 제외가 아니라 보류 (승인 쪽이 잡는다)
    assert decide("answer", P(True, False, q=True), Facts(handed_off=True)).allowed
    assert R.HANDED_OFF not in R.REASONS_BY_KIND["custom"] and R.HOLDS_BY_KIND["custom"] == (R.HANDED_OFF,)
    assert R.hold_label(R.HANDED_OFF) == "보류 · 영업팀에 넘어감"
    assert decide("regular", P(True), Facts(handed_off=True)).allowed                # 영업팀에 넘어간 고객 정기 콘텐츠는 미정 → 기본은 계속 보냄
    assert not decide("regular", P(True), Facts(handed_off=True), handed_off_blocks_regular=True).allowed
    assert R.ANSWERED_ON_SITE not in R.REASONS_BY_KIND["custom"]                    # 현장 답변 사유는 답변 메일만


# --- FR-108 보내기 직전 재확인 ------------------------------------------------
def test_recheck_catches_changes_after_approval():
    assert recheck("custom", P(True, True)).allowed
    assert recheck("custom", P(True, False)).reason == R.DECLINED                    # 승인 뒤 수신 거부
    assert recheck("custom", P(False, True)).reason == R.ABSENT                      # 참석 기록 정정
    assert recheck("regular", P(True, True, email="broken")).reason == R.BAD_CONTACT
    assert recheck("answer", P(True, True, q=True)).reroute == "custom"              # 동의로 바뀜 → 종류가 달라짐
    assert recheck("thank_you", P(True), Facts(already_sent=True)).allowed           # 재검사는 '이미 보냄'을 보지 않는다


def test_rule_table_lists_every_kind_with_its_reasons():
    rows = {r["kind"]: r for r in rule_table()}
    assert set(rows) == set(R.REASONS_BY_KIND)
    assert rows["answer"]["consent"] == "미동의" and rows["regular"]["attended"] == "무관"


def test_answer_switch_off_sends_decliners_the_thank_you_only():
    q = P(True, False, q=True)
    assert decide("answer", q).allowed and individual_kind(q) == "answer"
    assert not decide("answer", q, answer_enabled=False).allowed
    d = decide("custom", q, answer_enabled=False)
    assert d.reason == R.DECLINED and d.reroute is None and "꺼져 있음" in d.text
    assert individual_kind(q, answer_enabled=False) is None
    assert individual_kind(P(True, True, q=True), answer_enabled=False) == "custom"       # 동의자는 그대로
