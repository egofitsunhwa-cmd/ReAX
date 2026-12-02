"""관심사·추천 결과 검증 (NFR-014 환각 방지, FR-194).

LLM이든 규칙이든 결과는 이 검증을 통과해야 화면과 초안 생성으로 넘어간다.
실패 항목은 결과에서 빼지 않고 needs_review 와 사유로 남겨 담당자가 보게 한다.
"""
from __future__ import annotations

from datetime import date

from ai.context.reference import Reference, normalize_text
from ai.schemas.interest import Article, InterestResult, ParticipantContext, UNCLASSIFIED


HUMAN_ANSWER_PREFIX = "담당자 답변 필요: "      # 이 접두사의 사유는 담당자가 답변을 승인하면 내려간다


def validate(result: InterestResult, ctx: ParticipantContext, ref: Reference, articles: list[Article],
             send_date: date) -> InterestResult:
    issues: list[str] = []
    allowed = set(ref.topic_names) | {UNCLASSIFIED}
    if result.primary_topic not in allowed:
        issues.append(f"분류 체계에 없는 관심사 '{result.primary_topic}'")
        result.primary_topic = UNCLASSIFIED
    for tag in list(result.tags):
        if tag.topic not in ref.topic_names:
            issues.append(f"분류 체계에 없는 태그 '{tag.topic}' 제거")
            result.tags.remove(tag)
            continue
        if tag.source == "pre_question":
            if not ctx.pre_event_question or normalize_text(tag.evidence) not in normalize_text(ctx.pre_event_question):
                issues.append(f"근거 '{tag.evidence[:30]}'가 사전 질문 원문에 없음")
                tag.inferred = True
    rec = result.recommendation
    if rec.article_id:
        art = next((a for a in articles if a.article_id == rec.article_id), None)
        if art is None:
            issues.append(f"존재하지 않는 글 {rec.article_id} 추천 → 제거")
            result.recommendation = rec.model_copy(update={"article_id": None, "title": None, "url": None})
        elif art.published_at >= send_date:
            issues.append(f"발송 기준일({send_date}) 이후 글 {art.article_id} 추천 → 제거")
            result.recommendation = rec.model_copy(update={"article_id": None, "title": None, "url": None})
        elif art.title != rec.title:
            result.recommendation = rec.model_copy(update={"title": art.title, "url": art.url})
    if ctx.pre_event_question and rec.answer_status == "질문 없음":
        result.recommendation = result.recommendation.model_copy(update={"answer_status": "담당자 답변 필요"})
    if result.recommendation.answer_status == "담당자 답변 필요":
        # 상태값만 바꾸지 않고 '담당자 필요' 목록(needs_review)에도 반드시 남긴다
        why = ("관련 발행 글이 없어 추천하지 않음" if not result.recommendation.article_id
               else "추천 글이 질문에 직접 답하는지 확인 필요 (제목만으로는 판단 불가)")
        issues.append(HUMAN_ANSWER_PREFIX + why)
    if issues:
        result.needs_review = True
        result.review_reasons.extend(issues)
    return result
