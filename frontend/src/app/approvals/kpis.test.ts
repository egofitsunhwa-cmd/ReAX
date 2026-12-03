import { describe, expect, it } from "vitest";

import { approvalCards } from "./kpis";

const summary = { total: 7, individual: 2, delayed: 1, by_kind: {}, needs_re_request: 0, approved: 12, approved_today: 3 };
const rej = (fixed: boolean) => ({ fixed }) as never;

describe("approvalCards", () => {
  it("승인 대기 · 지연 · 승인 완료 · 반려 순서로 숫자와 이동할 곳을 만든다", () => {
    const cards = approvalCards({ summary, rejected: [rej(true), rej(false)] });
    expect(cards.map((c) => [c.label, c.value, c.href])).toEqual([
      ["승인 대기", "7통", "/approvals"],
      ["지연", "1통", "/approvals"],
      ["승인 완료", "12통", "/drafts"],
      ["반려", "2통", "/approvals?tab=rejected"],
    ]);
    expect(cards[1].danger).toBe(true);
    expect(cards[2].sub).toContain("오늘 3통");
    expect(cards[3].sub).toBe("고친 메일 1통");
  });

  it("옛 서버라 승인 완료 숫자가 없으면 — 로 보인다", () => {
    const { approved, approved_today, ...old } = summary;
    void approved; void approved_today;
    const cards = approvalCards({ summary: { ...old, delayed: 0 }, rejected: [] });
    expect(cards[2].value).toBe("—");
    expect(cards[1].danger).toBe(false);
  });
});
