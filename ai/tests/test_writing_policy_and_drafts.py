"""글쓰기 기준 검사(FR-086~095)와 초안 작성기(FR-057~084·199·200) 테스트."""
from datetime import date

from ai.agents.draft_writer import (ApprovedAnswer, ArticleRef, EventInfo, Recipient, josa, render, write_answer, write_custom, write_newsletter,
                                    write_regular, write_thank_you)
from ai.validators.writing_policy import check

EV = EventInfo("E01", "CEO 인사이트 특강", date(2026, 7, 9), "https://m.example", "https://s.example")
ART = ArticleRef("A32", "사내 자료를 AI에 넣어도 되는지 정하는 기준", "https://a32.example", "생성형 AI 보안·규정")
OK_BODY = "홍길동 대표님, 안녕하십니까.\n\n행사 자료를 안내드립니다.\n\n감사합니다."


def rules(rep):
    return {v.rule for v in rep.violations if v.severity == "error"}


def person(consent=True, title="대표이사", prev=None, attended=True):
    return Recipient("P1", "홍길동", title, "가온", "h@x.example", consent, attended, prev or [])


# ---------------------------------------------------------------- 정책 검사
def test_clean_text_passes():
    assert check("제목", OK_BODY).passed


def test_haeyo_and_banmal_flagged():
    assert "공식 문체" in rules(check("제목", OK_BODY + "\n\n자료를 보내 드려요."))
    assert "공식 문체" in rules(check("제목", OK_BODY + "\n\n자료를 보냈다."))


def test_reply_request_ending_allowed():
    assert check("제목", OK_BODY + "\n\n더 궁금하신 점은 이 메일에 답장해 주세요.").passed


def test_product_name_autofix():
    rep = check("이음진단 안내", OK_BODY + "\n\n부트캠프 과정을 소개합니다.")
    assert "공식 서비스명" in rules(rep)
    assert "이음 캠프" in rep.fixed_body and rep.fixed_subject == "이음 진단 안내"


def test_banned_expressions_and_symbols():
    r = rules(check("지금 바로 확인", OK_BODY + "\n\n혁신적인 과정입니다!! 😀"))
    assert {"과장 표현", "재촉 표현", "느낌표", "이모지"} <= r


def test_only_one_request():
    body = OK_BODY + "\n\n설문에 참여해 주시기 바랍니다.\n\n이 메일에 답장해 주세요."
    assert "요청 사항" in rules(check("제목", body))


def test_other_company_and_amount():
    rep = check("제목", OK_BODY + "\n\n한울메디칼은 3천만 원으로 시작했습니다.", recipient_company="가온",
                other_companies=["한울메디칼", "가온"])
    assert "고객사 정보" in rules(rep)
    assert any(v.rule == "고객사 정보" and v.severity == "warn" for v in rep.violations)
    # 발행 글 제목(「」) 안의 금액은 문제 삼지 않음
    assert check("제목", OK_BODY + "\n\n「예산 3천만 원으로 시작한 중견기업의 1년」을 보내 드립니다.").passed


def test_salutation_required():
    assert "수신자 호칭" in rules(check("제목", "안녕하십니까.\n\n안내드립니다."))


# ---------------------------------------------------------------- 감사 메일
def test_thank_you_has_links_and_single_request():
    d = write_thank_you(EV, person(), "김본부", materials_approved=True)
    body = render(d.body, person(), "김본부")
    assert d.status == "ready" and "https://m.example" in body and "https://s.example" in body
    assert body.startswith("홍길동 대표이사님") and "마케팅본부장 김본부" in body      # FR-087·074


def test_thank_you_blocked_without_links():
    ev = EventInfo("E05", "설명회", date(2026, 9, 10), "https://m.example", None)
    d = write_thank_you(ev, person(), "김본부", materials_approved=True)
    assert d.status == "blocked" and any("FR-198" in r for r in d.reasons)


def test_materials_link_only_when_instructor_approved():
    """FR-060: 강사 승인 전에는 발표 자료 링크·안내 문장을 넣지 않고, 이유를 초안에 남긴다. 설문 링크(FR-061)는 항상."""
    d = write_thank_you(EV, person(), "김본부")
    assert "m.example" not in d.body and "발표 자료" not in d.body and "https://s.example" in d.body
    assert d.status == "ready" and any("FR-060" in r for r in d.reasons)
    ok = write_thank_you(EV, person(), "김본부", materials_approved=True)
    assert "https://m.example" in ok.body and not any("FR-060" in r for r in ok.reasons)


def test_unapproved_materials_missing_url_does_not_block():
    ev = EventInfo("E09", "행사", date(2026, 9, 10), None, "https://s.example")
    assert write_thank_you(ev, person(), "김본부").status == "ready"                       # 승인 전에는 자료 링크가 없어도 막지 않는다
    assert write_thank_you(ev, person(), "김본부", materials_approved=True).status == "blocked"   # 승인했는데 링크가 비면 막는다


def test_thank_you_only_attendees():
    assert write_thank_you(EV, person(attended=False), "김본부").status == "excluded"


def test_unknown_title_uses_damdangja():
    d = write_thank_you(EV, person(title=None), "김본부")
    assert render(d.body, person(title=None), "김본부").startswith("홍길동 담당자님")


# ---------------------------------------------------------------- 맞춤 연락
def custom(**kw):
    base = dict(question="사내 자료를 넣어도 되는지 기준이 있나요?", topic="생성형 AI 보안·규정", recommendation=ART,
                answer_status="글로 안내 가능", adoption_level="planning", approved_answer=None, sender_name="김본부")
    base.update(kw)
    r = base.pop("recipient", person())
    return write_custom(EV, r, **base), r


def test_custom_answers_question_first_with_one_article():
    d, r = custom()
    body = render(d.body, r, "김본부")
    assert d.status == "ready" and d.article_ids == ["A32"]
    assert body.index("남겨 주신 질문") < body.index("「사내 자료를")                    # FR-065
    assert body.count("https://") == 1                                                  # FR-066
    assert "이 메일에 답장해 주세요" in body                                             # FR-200
    assert "이음 진단" in body                                                          # FR-067 동의자 도입 안내


def test_custom_without_basis_needs_answer_with_reference_article():
    d, r = custom(answer_status="담당자 답변 필요")
    body = render(d.body, r, "김본부")
    assert d.status == "needs_answer" and "[담당자 답변 필요]" in body                   # FR-053
    assert "직접적인 답은 아니지만 참고가 될 만한 글" in body                             # FR-054


def test_non_consent_gets_separate_answer_mail_without_service_intro():
    d, r = custom(recipient=person(consent=False))
    assert d.status == "excluded" and "답변 메일" in d.reasons[0]                          # 맞춤 연락은 만들지 않고 답변 메일로
    a = write_answer(EV, r, question="Q", approved_answer=ApprovedAnswer("확인한 기준을 정리해 드립니다.", ART), sender_name="김본부")
    body = render(a.body, r, "김본부")
    assert a.kind == "answer" and a.status == "ready"
    assert "이음 진단" not in body and "이음 캠프" not in body and body.count("https://") == 1   # FR-099·102·199


def test_answer_mail_needs_answer_when_no_basis_and_skips_field_answered():
    r = person(consent=False)
    assert write_answer(EV, r, question="Q", approved_answer=None, sender_name="김본부").status == "needs_answer"
    done = write_answer(EV, r, question="Q", approved_answer=ApprovedAnswer("답", None, "이운영"), sender_name="김본부")
    assert done.status == "excluded" and "이미 답한" in done.reasons[0]                      # 현장에서 이미 답한 질문 제외
    assert write_answer(EV, person(consent=True), question="Q", approved_answer=None, sender_name="김본부").status == "excluded"


def test_non_consent_without_question_excluded():
    d, _ = custom(recipient=person(consent=False), question=None)
    assert d.status == "excluded"


def test_consenting_without_question_still_gets_custom_even_without_article():
    d, r = custom(question=None, recommendation=None)
    assert d.status == "ready" and "글 없이 안내" in d.personalization and "https://" not in d.body   # 정책 §3.2


def test_newsletter_same_for_everyone_and_skips_when_no_articles():
    r = person(consent=True)
    n = write_newsletter(date(2026, 12, 7), r, [ART])
    assert n.kind == "newsletter" and n.status == "ready" and "12월 뉴스레터" in n.subject
    assert write_newsletter(date(2026, 12, 7), r, []).status == "excluded"
    assert write_newsletter(date(2026, 12, 7), person(consent=False), [ART]).status == "excluded"


def test_non_consent_no_reference_article_when_not_direct():
    d, _ = custom(recipient=person(consent=False), answer_status="담당자 답변 필요")
    assert d.article_ids == []                                                          # FR-102


def test_reattendance_sentence():
    d, r = custom(recipient=person(prev=["파트너 세미나"]))
    assert "지난 파트너 세미나에 이어" in render(d.body, r, "김본부") and "재참석 언급" in d.personalization


def test_approved_answer_reused_with_field_answerer():
    ans = ApprovedAnswer("사내 규정에 입력 가능한 자료 등급을 먼저 정합니다.", ART, "이운영")
    d, r = custom(answer_status="담당자 답변 필요", approved_answer=ans)
    body = render(d.body, r, "김본부")
    assert d.status == "ready" and "행사장에서 이운영이 말씀드린 내용" in body               # FR-195·196


def test_body_keeps_tokens_not_names():
    d, _ = custom()
    assert "홍길동" not in d.body and "{{호칭}}" in d.body                                # NFR-006


# ---------------------------------------------------------------- 정기 콘텐츠
def arts(n):
    return [ArticleRef(f"A{i}", f"글 제목 {i}", f"https://a{i}.example", "AI 도입 우선순위", "블로그", date(2026, 9, 20 + i))
            for i in range(n)]


def test_regular_max_three():
    d = write_regular(date(2026, 10, 5), person(), arts(5))
    assert d.status == "ready" and len(d.article_ids) == 3                               # FR-203


def test_regular_excluded_without_articles_or_consent():
    assert write_regular(date(2026, 10, 5), person(), []).status == "excluded"            # FR-080
    assert write_regular(date(2026, 10, 5), person(consent=False), arts(2)).status == "excluded"


def test_josa():
    assert josa("「제조 기업 사례」", "을/를").endswith("를") and josa("「정하는 기준」", "을/를").endswith("을")
