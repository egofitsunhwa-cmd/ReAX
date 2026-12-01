"""관심사 분류·글 추천 평가.

  python -m evaluation.evaluators.eval_interest          # 규칙만
  ANTHROPIC_API_KEY=... python -m evaluation.evaluators.eval_interest   # 규칙 + 에이전트

seen(가상데이터 질문)과 unseen(신규 회원 표현)을 나눠 정확도를 본다.
unseen 점수가 신규 회원에게 규칙만으로 충분한지를 판단하는 기준이다.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from ai.agents.interest_agent import InterestAgent
from ai.clients.llm import LLMClient
from ai.context.loader import load_articles
from ai.context.reference import load_reference
from ai.schemas.interest import UNCLASSIFIED, ParticipantContext

ROOT = Path(__file__).resolve().parents[2]


def _ctx(q: str) -> ParticipantContext:
    # 질문만으로 판단하도록 직함·설문은 비운다 (직함·행사 추정이 끼어들지 않게)
    return ParticipantContext(participant_id="EVAL", event_id="E00", event_name="평가", event_type="평가",
                              event_date=date(2026, 9, 1), name="-", email="-", company="-",
                              pre_event_question=q)


def run(send_date: str = "2026-10-01") -> dict:
    gold = json.loads((ROOT / "evaluation" / "datasets" / "question_topic_gold.json").read_text(encoding="utf-8"))
    ref = load_reference()
    ref.known_questions = {}  # 캐시 없이 순수 분류 성능을 본다
    agent = InterestAgent(ref, load_articles(ROOT / "data" / "raw" / "가상데이터"), date.fromisoformat(send_date), llm=LLMClient())
    report = {"engine": "rules+llm" if agent.llm.available else "rules"}
    for split in ("seen", "unseen"):
        rows, correct = [], 0
        art_ok = art_n = pick_ok = pick_n = false_direct = 0
        for g in gold[split]:
            r = agent.run(_ctx(g["q"]))
            pred = next((t.topic for t in r.tags if t.source == "pre_question"), UNCLASSIFIED)
            ok = pred == g["topic"]
            correct += ok
            row = {"q": g["q"], "gold": g["topic"], "pred": pred, "ok": ok,
                   "article": r.recommendation.article_id, "status": r.recommendation.answer_status}
            if "article" in g:
                art_n += 1
                exp = g["article"]
                a_ok = (r.recommendation.article_id == exp and r.recommendation.answer_status == "글로 안내 가능") if exp \
                    else r.recommendation.answer_status == "담당자 답변 필요"
                art_ok += a_ok
                if exp:
                    pick_n += 1
                    pick_ok += r.recommendation.article_id == exp
                elif r.recommendation.answer_status == "글로 안내 가능":
                    false_direct += 1
                row["gold_article"] = exp
                row["article_ok"] = a_ok
            rows.append(row)
        report[split] = {"topic_accuracy": round(correct / len(gold[split]), 3), "n": len(gold[split]), "rows": rows}
        if art_n:
            report[split]["article_or_handoff_accuracy"] = round(art_ok / art_n, 3)
            report[split]["article_pick_accuracy"] = round(pick_ok / pick_n, 3)
            report[split]["false_direct_answer"] = false_direct
    out = ROOT / "evaluation" / "reports" / f"interest_eval_{report['engine']}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run()
    print("engine:", rep["engine"])
    for split in ("seen", "unseen"):
        s = rep[split]
        print(f"\n[{split}] 관심사 정확도 {s['topic_accuracy']} (n={s['n']})"
              + (f" · 추천 글 선택 정확도 {s['article_pick_accuracy']} · 답변 상태 정확도 {s['article_or_handoff_accuracy']}"
                 f" · 잘못된 '글로 안내 가능' {s['false_direct_answer']}건" if "article_or_handoff_accuracy" in s else ""))
        for r in s["rows"]:
            mark = "O" if r["ok"] else "X"
            extra = f" | 글 {r['article']} {r['status']}" + (f" (기대 {r['gold_article']}, {'O' if r['article_ok'] else 'X'})" if "gold_article" in r else "")
            print(f" {mark} {r['q'][:28]:<28} 정답={r['gold']} 예측={r['pred']}{extra}")
