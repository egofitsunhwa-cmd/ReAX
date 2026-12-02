"""관심사 → 발행 글 한 편 추천 (FR-044~051, FR-194).

- 후보: 대표 관심사와 같은 주제이면서 발송 기준일 이전에 발행된 글
- 점수: 질문-제목 유사도 0.75 + 대상 독자 일치 0.2 + 최신성 0.05 (질문이 없으면 독자·최신성으로 고름)
- 답변 상태는 세 구간으로 나눈다 (발행 글은 제목만 있으므로 보수적으로 판단)
    유사도 >= DIRECT_ANSWER  -> '글로 안내 가능'
    유사도 <  NO_ANSWER      -> '담당자 답변 필요'
    그 사이 (gray)           -> 에이전트가 판단, 에이전트가 없으면 '담당자 답변 필요'
- 맞는 글이 없으면 억지로 추천하지 않고 미충족 관심사로 남긴다 (FR-050·051)
    · 주제에 발행 글이 없을 때, 또는 유사도가 매우 낮아 에이전트가 '관련 글 없음'으로 판단했을 때 추천하지 않는다
    · 에이전트를 쓸 수 없을 때는 주제가 같은 글을 '참고용'으로 남기고 담당자 확인 상태로 둔다
"""
from __future__ import annotations

from datetime import date

from ai.context.reference import Reference, similarity
from ai.schemas.interest import Article, ParticipantContext, Recommendation, UNCLASSIFIED

DIRECT_ANSWER = 0.40
NO_ANSWER = 0.10
GRAY_NOTE = "글이 질문에 답하는지 확인 필요"
NO_DIRECT_NOTE = "질문에 직접 답하는 글이 없음"


def recommend(ctx: ParticipantContext, topic: str, articles: list[Article], ref: Reference,
              send_date: date) -> Recommendation:
    has_q = bool(ctx.pre_event_question)
    if topic == UNCLASSIFIED:
        return Recommendation(reason="관심사를 정하지 못해 추천하지 않음 (담당자 확인)",
                              answer_status="담당자 답변 필요" if has_q else "질문 없음")
    pool = [a for a in articles if a.topic == topic and a.published_at < send_date]
    if not pool:
        return Recommendation(topic=topic, reason=f"'{topic}' 주제로 {send_date} 이전에 발행된 글이 없음 → 미충족 관심사로 기록",
                              answer_status="담당자 답변 필요" if has_q else "질문 없음")
    audience = ref.title_audience.get(ctx.job_title or "")
    newest = max(a.published_at for a in pool)
    oldest = min(a.published_at for a in pool)
    span = max((newest - oldest).days, 1)

    def score(a: Article) -> tuple[float, float]:
        q_sim = similarity(ctx.pre_event_question, a.title) if has_q else 0.0
        aud = 1.0 if audience and a.audience == audience else 0.0
        rec = (a.published_at - oldest).days / span
        return round(0.75 * q_sim + 0.2 * aud + 0.05 * rec, 3), q_sim

    best = max(pool, key=lambda a: score(a)[0])
    total, q_sim = score(best)
    parts = [f"관심사 '{topic}' 일치"]
    if has_q:
        parts.append(f"질문과 제목 유사도 {q_sim:.2f}")
    if audience and best.audience == audience:
        parts.append(f"대상 독자 '{audience}' 일치")
    parts.append(f"{best.published_at} 발행")
    if not has_q:
        status = "질문 없음"
    elif q_sim >= DIRECT_ANSWER:
        status = "글로 안내 가능"
    elif q_sim < NO_ANSWER:
        status = "담당자 답변 필요"
        parts.append(NO_DIRECT_NOTE)
    else:
        status = "담당자 답변 필요"
        parts.append(GRAY_NOTE)
    return Recommendation(article_id=best.article_id, title=best.title, url=best.url, topic=topic,
                          reason=" · ".join(parts), score=total, answer_status=status)


def candidates(question: str, topic: str, articles: list[Article], send_date: date, k: int = 4,
               all_topics: bool = False, per_topic: int = 2) -> list[Article]:
    """에이전트에게 보여 줄 후보 글 (발송 기준일 이전만).

    all_topics=False: 규칙이 고른 주제의 상위 k편 + 전체 상위 k편 (주제는 맞고 답변 여부만 애매할 때)
    all_topics=True : 주제별 상위 per_topic편 (규칙이 주제를 못 정했을 때, 글 수가 늘어도 후보 수가 일정)
    """
    pool = [a for a in articles if a.published_at < send_date]
    by_sim = sorted(pool, key=lambda a: (similarity(question, a.title), a.published_at), reverse=True)
    if all_topics:
        out, seen = [], {}
        for a in by_sim:
            if seen.get(a.topic, 0) < per_topic:
                out.append(a)
                seen[a.topic] = seen.get(a.topic, 0) + 1
        return out
    same = [a for a in by_sim if a.topic == topic][:k]
    return (same + [a for a in by_sim if a not in same])[: 2 * k]
