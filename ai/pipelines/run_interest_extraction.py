"""관심사 추출 파이프라인 실행.

예)
  python -m ai.pipelines.run_interest_extraction                    # 가상데이터 전체, 규칙만
  ANTHROPIC_API_KEY=... python -m ai.pipelines.run_interest_extraction   # 자신 없는 건만 LLM 에이전트
  python -m ai.pipelines.run_interest_extraction --send-date 2026-07-10 --event E01

결과: data/processed/interest_results.json, interest_results.csv
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path

from ai.agents.interest_agent import InterestAgent
from ai.clients.llm import LLMClient
from ai.context.loader import load_articles, load_participants
from ai.context.reference import load_reference

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None) -> dict:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default=str(ROOT / "data" / "raw" / "가상데이터"))
    p.add_argument("--out-dir", default=str(ROOT / "data" / "processed"))
    p.add_argument("--send-date", default="2026-10-01", help="발송 기준일. 이 날짜 이전 발행 글만 추천 (FR-194)")
    p.add_argument("--event", default=None, help="특정 행사만 (예: E01)")
    p.add_argument("--attended-only", action="store_true", help="참석자만 처리")
    args = p.parse_args(argv)

    data_dir, out_dir = Path(args.data_dir), Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ref = load_reference()
    articles = load_articles(data_dir)
    people = load_participants(data_dir)
    if args.event:
        people = [c for c in people if c.event_id == args.event]
    if args.attended_only:
        people = [c for c in people if c.attended]
    agent = InterestAgent(ref, articles, date.fromisoformat(args.send_date), llm=LLMClient())

    results = [(c, agent.run(c)) for c in people]

    (out_dir / "interest_results.json").write_text(json.dumps(
        [{"participant": c.model_dump(mode="json", include={"participant_id", "event_id", "job_title", "attended",
                                                              "marketing_consent", "pre_event_question"}),
          "result": r.model_dump(mode="json")} for c, r in results], ensure_ascii=False, indent=2), encoding="utf-8")
    with (out_dir / "interest_results.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["participant_id", "event_id", "직함", "참석", "사전 질문", "대표 관심사", "근거 출처", "추정 여부",
                    "기타 관심사", "도입 의도", "도입 근거", "추천 글", "추천 이유", "답변 상태", "엔진", "담당자 확인", "확인 사유"])
        for c, r in results:
            top = r.tags[0] if r.tags else None
            w.writerow([c.participant_id, c.event_id, c.job_title, c.attended, c.pre_event_question or "",
                        r.primary_topic, top.source if top else "", "추정" if top and top.inferred else "",
                        " / ".join(t.topic for t in r.tags[1:3]), r.adoption.level, " / ".join(r.adoption.reasons),
                        r.recommendation.title or "", r.recommendation.reason, r.recommendation.answer_status,
                        r.engine, "Y" if r.needs_review else "", " / ".join(r.review_reasons)])

    with_q = [r for c, r in results if c.pre_event_question]
    summary = {
        "처리 건수": len(results),
        "LLM 사용": agent.llm.available,
        "사전 질문 있음": len(with_q),
        "대표 관심사 분포": Counter(r.primary_topic for _, r in results).most_common(),
        "대표 관심사 근거": Counter(r.tags[0].source if r.tags else "none" for _, r in results).most_common(),
        "답변 상태(질문 있음)": Counter(r.recommendation.answer_status for r in with_q).most_common(),
        "추천 글 없음": sum(1 for _, r in results if not r.recommendation.article_id),
        "도입 의도": Counter(r.adoption.level for _, r in results).most_common(),
        "담당자 확인 필요": sum(1 for _, r in results if r.needs_review),
        "엔진": Counter(r.engine for _, r in results).most_common(),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    main()
