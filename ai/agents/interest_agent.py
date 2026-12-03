"""관심사 추출 에이전트 (Q-01, FR-036~043·049·053, NFR-014~018).

처리 순서
 1. 확인된 질문 캐시(known_questions)에 같은 질문이 있으면 그대로 사용 → LLM 호출 없음
 2. 규칙 추출기로 사전 질문·설문 Q5·직함·행사 유형을 판단
 3. 규칙이 자신 없는 경우만 LLM 에이전트 호출
    - 사전 질문 점수가 낮을 때 (새로운 표현의 질문)
    - 직함이 사전에 없을 때 (새로운 직함)
    - 추천 글이 질문에 답하는지 애매할 때 (후보 글 목록을 함께 보여 줌)
 4. 우선순위(사전 질문 > 설문 Q5 > 직함 > 행사)로 합쳐 대표 관심사 결정
 5. 관심사에 맞는 글 한 편 추천, 근거가 없으면 '담당자 답변 필요'
 6. 검증기 통과 후 반환. LLM이 없거나 실패하면 '담당자 확인'으로 표시

LLM에는 이름·이메일·회사명을 보내지 않는다 (NFR-004·005). 질문, 직함, 행사 유형, 설문 Q5·Q6만 보낸다.
"""
from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import MutableMapping, Optional

from ai.agents.rule_extractor import (QUESTION_CONFIDENT, adoption_signal, tags_from_event, tags_from_question,
                                      tags_from_survey, tags_from_title)
from ai.clients.llm import DEFAULT_MODELS, LLMClient
from ai.context.reference import Reference, normalize_text
from ai.retrieval.content_matcher import GRAY_NOTE, NO_DIRECT_NOTE, candidates, recommend
from ai.schemas.interest import (SOURCE_PRIORITY, UNCLASSIFIED, Article, InterestResult, InterestTag,
                                 ParticipantContext, Recommendation)
from ai.validators.interest_validator import validate

PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "interest_extraction_v1.md"

RECORD_INTEREST_TOOL = {
    "name": "record_interest",
    "description": "참가자 관심사 분석 결과를 기록한다",
    "input_schema": {
        "type": "object",
        "properties": {
            "topics": {"type": "array", "maxItems": 2, "items": {"type": "object", "properties": {
                "topic": {"type": "string"}, "evidence": {"type": "string"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1}},
                "required": ["topic", "evidence", "confidence"]}},
            "new_topic_suggestion": {"type": ["string", "null"]},
            "adoption_signals": {"type": "array", "items": {"type": "string"}},
            "needs_human_answer": {"type": "boolean"},
            "title_audience": {"type": ["string", "null"]},
            "best_article_id": {"type": ["string", "null"]},
            "specific_interest": {"type": ["string", "null"]},
            "purpose": {"type": ["string", "null"]},
            "reason": {"type": "string"},
        },
        "required": ["topics", "needs_human_answer", "reason"],
    },
}


def _load_prompt() -> tuple[str, str]:
    text = PROMPT_PATH.read_text(encoding="utf-8")
    system = text.split("## system", 1)[1].split("## user", 1)[0].strip()
    user = text.split("## user", 1)[1].strip()
    return system, user


class InterestAgent:
    def __init__(self, ref: Reference, articles: list[Article], send_date: date, llm: Optional[LLMClient] = None,
                 llm_cache: Optional[MutableMapping[str, dict]] = None, approved_questions: Optional[set[str]] = None):
        self.approved_questions = approved_questions or set()   # 담당자가 답변을 승인한 질문(정규화). 주제 유무와 상관없이 '답변 있음'
        self.llm_cache = llm_cache        # 같은 입력의 LLM 결과 재사용 (비용·결과 흔들림 방지)
        self.ref = ref
        self.articles = articles
        self.send_date = send_date
        self.llm = llm
        ref.learn_audience_topics(articles)
        self._system, self._user_tpl = _load_prompt()

    # --- LLM 단계 -------------------------------------------------------
    def _ask_llm(self, ctx: ParticipantContext, cands: list[Article]) -> Optional[dict]:
        if not self.llm or (self.llm_cache is None and not self.llm.available):
            return None
        taxonomy = "\n".join(self._taxonomy_line(t, s) for t, s in self.ref.topics.items())
        cand_txt = "\n".join(f"- {a.article_id} | {a.topic} | {a.audience} | {a.title}" for a in cands) or "없음"
        s = ctx.survey
        user = self._user_tpl.format(
            taxonomy=taxonomy, audiences=", ".join(sorted(set(self.ref.title_audience.values()))),
            known_titles=", ".join(self.ref.title_audience), event_type=ctx.event_type,
            job_title=ctx.job_title or "없음", question=ctx.pre_event_question or "없음",
            q5=(s.desired_topic if s else None) or "없음", q6=(s.adoption_intent if s else None) or "없음",
            candidates=cand_txt,
        )
        model = getattr(self.llm, "model", "") or DEFAULT_MODELS["openai"]   # 키가 없어도 저장된 답은 찾을 수 있게
        key = hashlib.sha1(f"{model}\n{self._system}\n{user}".encode()).hexdigest()
        if self.llm_cache is not None and key in self.llm_cache:
            return self.llm_cache[key]
        if not self.llm.available:
            return None
        out = self.llm.call_tool(self._system, user, RECORD_INTEREST_TOOL)
        if out is not None and self.llm_cache is not None:      # 성공한 결과만 저장
            self.llm_cache[key] = out
        return out

    @staticmethod
    def _taxonomy_line(topic: str, spec: dict) -> str:
        """프롬프트용 사전 한 줄: ID·정의·포함·제외 기준(경계 주제)을 함께 보여 준다."""
        line = f"- {topic} ({spec.get('id', '-')}): {spec.get('definition') or spec.get('description', '')}"
        if spec.get("include"):
            line += " | 포함: " + ", ".join(spec["include"])
        if spec.get("exclude"):
            line += " | 제외: " + ", ".join(f"{e['condition']}→{e['target_id']}" for e in spec["exclude"])
        if spec.get("examples"):
            line += " | 예: " + " / ".join(spec["examples"][:2])
        return line

    @staticmethod
    def _merge(tags: list[InterestTag]) -> list[InterestTag]:
        """우선순위 병합: 같은 주제는 가장 우선순위 높은 근거 하나만 남긴다 (FR-040)."""
        merged: dict[str, InterestTag] = {}
        for tag in sorted(tags, key=lambda t: (SOURCE_PRIORITY[t.source], -t.confidence)):
            merged.setdefault(tag.topic, tag)
        return sorted(merged.values(), key=lambda t: (SOURCE_PRIORITY[t.source], -t.confidence))

    # --- 실행 -----------------------------------------------------------
    def run(self, ctx: ParticipantContext) -> InterestResult:
        review: list[str] = []
        engine = "rules"
        q = ctx.pre_event_question
        cached = self.ref.known_questions.get(normalize_text(q)) if q else None

        # 1) 규칙 (또는 캐시)
        if cached:
            engine = "cache"
            q_tags = [InterestTag(topic=cached["topic"], source="known_question", evidence=q, confidence=1.0,
                                  inferred=False)]
            q_score = 1.0
        else:
            q_tags, q_score = tags_from_question(ctx, self.ref, self.articles)
        t_tags, unknown_title = tags_from_title(ctx, self.ref)
        s_tags = tags_from_survey(ctx, self.ref)
        low_s = bool(ctx.survey and ctx.survey.desired_topic and not s_tags)   # 사전과 맞지 않는 Q5 자유 서술 (FR-037)
        other = s_tags + tags_from_event(ctx, self.ref)
        ordered = self._merge(q_tags + t_tags + other)
        primary = ordered[0].topic if ordered else UNCLASSIFIED
        rec = self._cached_rec(cached) if cached and cached.get("article_id") else \
            recommend(ctx, primary, self.articles, self.ref, self.send_date)

        # 2) 규칙이 자신 없을 때만 에이전트
        low_q = bool(q and not cached and q_score < QUESTION_CONFIDENT)
        no_direct = bool(q and not cached and NO_DIRECT_NOTE in rec.reason)   # 유사도 매우 낮음 → 관련 글이 있는지 에이전트가 판단 (FR-050)
        approved = bool(q and normalize_text(q) in self.approved_questions)
        gray = bool(q and not cached and not approved and (GRAY_NOTE in rec.reason or no_direct))
        llm_out, title_out, llm_failed, cands = None, None, False, []

        # 2-a) 사전 질문: 분류가 애매하거나 추천 글이 질문에 답하는지 애매할 때만 에이전트.
        #      질문과 후보 글만 보낸다 (직함·설문·행사 유형 제외) → 같은 질문은 누구에게나 같은 판단, 캐시 공유.
        if low_q or gray:
            cands = candidates(q, primary, self.articles, self.send_date, all_topics=low_q)
            llm_out = self._ask_llm(ctx.model_copy(update={"job_title": None, "survey": None, "event_type": "미상"}), cands)
            if llm_out:
                engine = "rules+llm"
                if low_q:
                    q_tags = [InterestTag(topic=i["topic"], source="pre_question", evidence=i.get("evidence") or q,
                                          confidence=float(i.get("confidence", 0.5)), inferred=True)
                              for i in llm_out.get("topics", [])[:2] if i.get("topic") in self.ref.topics]
                ordered = self._merge(q_tags + t_tags + other)
                primary = ordered[0].topic if ordered else UNCLASSIFIED
                rec = recommend(ctx, primary, self.articles, self.ref, self.send_date)
                best = next((x for x in cands if x.article_id == llm_out.get("best_article_id")), None)
                if best:
                    status = "담당자 답변 필요" if llm_out.get("needs_human_answer") else "글로 안내 가능"
                    rec = Recommendation(article_id=best.article_id, title=best.title, url=best.url, topic=best.topic,
                                         reason=f"에이전트 판단: {llm_out.get('reason', '')}".strip(), score=rec.score,
                                         answer_status=status)
                elif not llm_out.get("best_article_id"):
                    # FR-050: 에이전트가 후보 중 질문과 관련된 글이 하나도 없다고 판단하면 추천하지 않고 미충족 관심사로 남긴다
                    #         (대상 독자에 따라 규칙이 고른 글이 달라도 같은 질문은 같은 결론)
                    rec = Recommendation(topic=primary if primary != UNCLASSIFIED else None, score=rec.score,
                                         reason=f"에이전트 판단: 질문과 관련된 발행 글 없음 → 추천하지 않음 ({llm_out.get('reason', '')})".strip(),
                                         answer_status="담당자 답변 필요")
                elif llm_out.get("needs_human_answer"):
                    rec = rec.model_copy(update={"answer_status": "담당자 답변 필요"})
            else:
                llm_failed = True
                if low_q:
                    review.append("사전 질문 분류 신뢰도 낮음 → 담당자 확인" + ("" if self.llm and self.llm.available else " (LLM 미사용)"))
                if gray:
                    review.append("추천 글이 질문에 답하는지 확인 필요" + ("" if self.llm and self.llm.available else " (LLM 미사용)"))

        # 2-b) 직함 사전에 없는 새 직함: 질문 없이 직함만 보내 대상 독자를 제안받는다
        if unknown_title:
            title_out = self._ask_llm(ctx.model_copy(update={"pre_event_question": None, "survey": None}), [])
            aud = (title_out or {}).get("title_audience")
            if aud in set(self.ref.title_audience.values()):
                engine = "rules+llm"
                t_tags = [InterestTag(topic=t, source="job_title", evidence=f"{ctx.job_title} → {aud} (에이전트 제안)",
                                      confidence=round(0.4 * share + 0.1, 3), inferred=True)
                          for t, share in self.ref.audience_topics.get(aud, [])[:2]]
                review.append(f"새 직함 '{ctx.job_title}' → '{aud}' 매핑 확인 필요")
                ordered = self._merge(q_tags + t_tags + other)
                primary = ordered[0].topic if ordered else UNCLASSIFIED
            else:
                llm_failed = llm_failed or not title_out
                review.append(f"직함 '{ctx.job_title}'이 직함 사전에 없음 → 매핑 추가 필요")
        new_topic = llm_out.get("new_topic_suggestion") if llm_out else None

        # 2-1) 설문 Q5 자유 서술: 사전 주제와 맞지 않으면 질문·직함을 가린 채 따로 LLM 분류 (FR-037)
        if low_s:
            s_out = self._ask_llm(ctx.model_copy(update={"pre_event_question": None, "job_title": None}), [])
            if s_out:
                engine = "rules+llm"
                s_tags = [InterestTag(topic=i["topic"], source="survey_q5", evidence=ctx.survey.desired_topic,
                                      confidence=float(i.get("confidence", 0.5)), inferred=True)
                          for i in s_out.get("topics", [])[:2] if i.get("topic") in self.ref.topics]
                if not s_tags:
                    review.append("설문 Q5 자유 서술이 분류 기준에 맞지 않음 → 담당자 확인")
                    new_topic = new_topic or s_out.get("new_topic_suggestion")
                ordered = self._merge(q_tags + t_tags + s_tags + tags_from_event(ctx, self.ref))
                new_primary = ordered[0].topic if ordered else UNCLASSIFIED
                if new_primary != primary and not q and not cached:
                    rec = recommend(ctx, new_primary, self.articles, self.ref, self.send_date)
                primary = new_primary
            else:
                llm_failed = True
                review.append("설문 Q5 자유 서술을 분류하지 못함 → 담당자 확인" + ("" if self.llm and self.llm.available else " (LLM 미사용)"))
        if q and not any(t.source in ("pre_question", "known_question") for t in ordered):
            review.append("사전 질문의 관심사를 정하지 못함 (질문 외 근거로 대표 관심사 결정)")

        if approved and rec.answer_status == "담당자 답변 필요":
            # 담당자가 이미 답변을 승인한 질문은 새 신청자에게도 '답변 있음' (FR-195). 담당자 필요 항목으로 다시 올리지 않는다
            rec = rec.model_copy(update={"answer_status": "글로 안내 가능", "reason": "담당자가 승인한 답변 사용 (답변 모음)"})

        # 3) 도입 의도 (리드 판정은 C의 rules)
        adoption = adoption_signal(ctx, self.ref)
        if llm_out and llm_out.get("adoption_signals"):
            extra = [s for s in llm_out["adoption_signals"] if q and normalize_text(s) in normalize_text(q)]
            if extra and adoption.level == "none":
                adoption = adoption.model_copy(update={"level": "planning", "evidence": extra,
                                                       "reasons": ["에이전트가 도입 계획 표현을 찾음"]})

        result = InterestResult(
            participant_id=ctx.participant_id, event_id=ctx.event_id, primary_topic=primary, tags=ordered,
            adoption=adoption, recommendation=rec, engine=engine, needs_review=bool(review),
            review_reasons=review, new_topic_suggestion=new_topic, llm_failed=llm_failed,
            survey_tags=s_tags, specific_interest=(llm_out or {}).get("specific_interest"), purpose=(llm_out or {}).get("purpose"),
        )
        return validate(result, ctx, self.ref, self.articles, self.send_date)

    def _cached_rec(self, cached: dict) -> Recommendation:
        art = next((a for a in self.articles if a.article_id == cached["article_id"]), None)
        return Recommendation(article_id=cached["article_id"], title=art.title if art else None,
                              url=art.url if art else None, topic=cached["topic"],
                              reason="담당자가 확인한 질문의 추천 글 재사용 (FAQ)", score=1.0,
                              answer_status=cached.get("answer_status", "글로 안내 가능"))
