"""규칙 기반 관심사 추출기 (LLM 없이 항상 동작하는 1차 판단).

- 사전 질문: 주제 키워드 + 같은 주제 발행 글 제목과의 유사도로 점수화
- 설문 Q5: 분류 체계의 주제명과 일치하면 그대로 사용
- 직함: 직함 → 대상 독자 → 발행 글에서 계산한 대상 독자별 주제 비율 (추정)
- 행사 유형: 행사 유형별 기본 주제 (추정)
- 도입 의도: 사전 질문의 계획·예산 표현 + 설문 Q6·Q7
"""
from __future__ import annotations

from dataclasses import dataclass

from ai.context.reference import Reference, normalize_text, similarity
from ai.schemas.interest import AdoptionSignal, Article, InterestTag, ParticipantContext

QUESTION_CONFIDENT = 0.55   # 이 값 이상이면 규칙 판단을 그대로 사용
QUESTION_MINIMUM = 0.30     # 이 값 미만이면 '분류 불가' → 에이전트 또는 담당자


@dataclass
class QuestionScore:
    topic: str
    score: float
    evidence: str


def score_question(question: str, ref: Reference, articles: list[Article]) -> list[QuestionScore]:
    """질문을 각 주제에 대해 0~1로 점수화해 높은 순으로 돌려준다."""
    qn = normalize_text(question)
    results = []
    for topic, spec in ref.topics.items():
        hits = [k for k in spec.get("keywords", []) if normalize_text(k) in qn]
        kw = min(1.0, 0.45 * len(hits))
        titles = [a.title for a in articles if a.topic == topic]
        sim = max((similarity(question, t) for t in titles), default=0.0)
        score = round(min(1.0, 0.6 * kw + 0.8 * sim), 3)
        evidence = ", ".join(hits) if hits else ""
        results.append(QuestionScore(topic, score, evidence))
    return sorted(results, key=lambda r: r.score, reverse=True)


def tags_from_question(ctx: ParticipantContext, ref: Reference, articles: list[Article]) -> tuple[list[InterestTag], float]:
    if not ctx.pre_event_question:
        return [], 1.0
    scores = score_question(ctx.pre_event_question, ref, articles)
    top = scores[0]
    if top.score < QUESTION_MINIMUM:
        return [], top.score
    tags = [InterestTag(topic=top.topic, source="pre_question", evidence=ctx.pre_event_question,
                        confidence=top.score, inferred=top.score < QUESTION_CONFIDENT)]
    # 두 번째 주제가 거의 같은 점수면 함께 남긴다 (예: 진단 결과를 인사 평가와 연결)
    if len(scores) > 1 and scores[1].score >= QUESTION_CONFIDENT and top.score - scores[1].score < 0.1:
        tags.append(InterestTag(topic=scores[1].topic, source="pre_question", evidence=ctx.pre_event_question,
                                confidence=scores[1].score, inferred=True))
    return tags, top.score


def tags_from_survey(ctx: ParticipantContext, ref: Reference) -> list[InterestTag]:
    s = ctx.survey
    if not s or not s.desired_topic:
        return []
    if s.desired_topic in ref.topics:
        return [InterestTag(topic=s.desired_topic, source="survey_q5", evidence=s.desired_topic,
                            confidence=0.9, inferred=False)]
    best = max(ref.topics, key=lambda t: similarity(s.desired_topic, t))
    sim = similarity(s.desired_topic, best)
    if sim >= 0.5:
        return [InterestTag(topic=best, source="survey_q5", evidence=s.desired_topic, confidence=round(sim, 3),
                            inferred=True)]
    return []


def tags_from_title(ctx: ParticipantContext, ref: Reference) -> tuple[list[InterestTag], bool]:
    """직함으로 추정. 두 번째 값은 '직함이 사전에 없음' 여부 (에이전트·담당자 확인 대상)."""
    if not ctx.job_title:
        return [], False
    audience = ref.title_audience.get(ctx.job_title)
    if not audience:
        return [], True
    dist = ref.audience_topics.get(audience, [])
    return [InterestTag(topic=t, source="job_title", evidence=f"{ctx.job_title} → {audience}",
                        confidence=round(0.4 * share + 0.2, 3), inferred=True) for t, share in dist[:2]], False


def tags_from_event(ctx: ParticipantContext, ref: Reference) -> list[InterestTag]:
    return [InterestTag(topic=t, source="event_type", evidence=f"{ctx.event_name} ({ctx.event_type})",
                        confidence=0.2, inferred=True) for t in ref.event_type_topics.get(ctx.event_type, [])]


def adoption_signal(ctx: ParticipantContext, ref: Reference) -> AdoptionSignal:
    evidence, reasons, level = [], [], "none"
    q = normalize_text(ctx.pre_event_question or "")
    strong = [k for k in ref.adoption_keywords.get("strong", []) if normalize_text(k) in q]
    planning = [k for k in ref.adoption_keywords.get("planning", []) if normalize_text(k) in q]
    if strong:
        level = "strong"; evidence.append(ctx.pre_event_question); reasons.append("사전 질문에 구체적 요청: " + ", ".join(strong))
    elif planning:
        level = "planning"; evidence.append(ctx.pre_event_question); reasons.append("사전 질문이 도입 계획·범위를 다룸: " + ", ".join(planning))
    s = ctx.survey
    if s and s.adoption_intent == "yes":
        level = "strong"; evidence.append("설문 Q6: 예"); reasons.append("설문에서 도입 검토 '예'")
    elif s and s.adoption_intent == "considering":
        if level == "none":
            level = "planning"
        evidence.append("설문 Q6: 검토 중"); reasons.append("설문에서 도입 '검토 중'")
    if s and s.contact_requested:
        evidence.append("설문 Q7: 연락 희망"); reasons.append("담당자 연락 희망")
    return AdoptionSignal(level=level, evidence=evidence, reasons=reasons)
