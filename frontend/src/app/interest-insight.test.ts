import { describe, expect, it } from "vitest";

import type { InterestRecord, Unmet } from "@/lib/b/types";

import { summarize } from "./interest-insight";

const rec = (topic: string) => ({ primary_topic: topic }) as InterestRecord;
const unmet = (over: Partial<Unmet> = {}) =>
  ({
    "답하는 글이 없는 질문": [],
    "주제별 미충족 질문 수": [],
    "추천 글 없는 관심사": [],
    "발행 글이 없는 주제": [],
    "새 주제 제안": [],
    ...over,
  }) as Unmet;

describe("summarize", () => {
  it("분류 불가를 빼고 상위 3개 주제의 비중을 계산한다", () => {
    const records = [
      ...Array(4).fill("A"),
      ...Array(3).fill("B"),
      ...Array(2).fill("C"),
      "D",
      "분류 불가",
    ].map(rec);
    const r = summarize(records, unmet());
    expect(r.total).toBe(10);
    expect(r.topics.map((t) => [t.topic, t.percent])).toEqual([
      ["A", 40],
      ["B", 30],
      ["C", 20],
    ]);
    expect(r.gap).toBeNull();
  });

  it("추천 글이 없는 주제 중 비중이 큰 주제를 기획 제안으로 든다", () => {
    const records = [...Array(3).fill("A"), ...Array(2).fill("B")].map(rec);
    const r = summarize(records, unmet({ "추천 글 없는 관심사": [["B", 2]] }));
    expect(r.gap).toEqual({ topic: "B", reason: "no_article" });
  });

  it("글 없는 주제가 없으면 답 못 한 질문이 가장 많은 주제를 든다", () => {
    const r = summarize([rec("A")], unmet({ "주제별 미충족 질문 수": [["C", 5]] }));
    expect(r.gap).toEqual({ topic: "C", reason: "unmet_questions" });
  });
});
