import { describe, expect, it } from "vitest";

import type { BatchStatus, ThankYouMonitor } from "@/lib/b/types";

import { summarize } from "./thank-you-summary";

const mon = (id: string, state: string, over: Partial<ThankYouMonitor> = {}) =>
  ({ event_id: id, name: `행사 ${id}`, ended: true, attendees: 10, state, missing: 0, overdue: 0, overdue_days: 0,
     scheduled_send_at: "2026-07-10T09:00:00+09:00", sent: 0, drafts: 10, ...over }) as ThankYouMonitor;
const cust = (m: ThankYouMonitor, over: Partial<BatchStatus> = {}) =>
  ({ m, s: { drafts: 5, expired: 0, delay: {}, ...over } as BatchStatus });

describe("summarize (대시보드 감사 메일 카드)", () => {
  it("누락·지연 행사를 위험으로, 나머지를 준수로 센다", () => {
    const a = mon("E1", "미생성", { missing: 10 });
    const b = mon("E2", "승인 지연", { overdue: 3, overdue_days: 5 });
    const c = mon("E3", "발송 완료", { sent: 10 });
    const r = summarize([a, b, c, mon("E4", "종료 전", { ended: false })], [cust(a), cust(b, { delay: { "승인 지연": 3 } }), cust(c)]);
    expect(r.onTime).toEqual({ ok: 1, total: 3 });
    expect(r.risks.map((x) => [x.eventId, x.tone])).toEqual([["E1", "danger"], ["E2", "warn"]]);
    expect(r.risks[1].detail).toContain("지연 5일");
    expect(r.custom).toEqual({ percent: 67, ok: 2, total: 3 });
    expect(r.healthy?.eventId).toBe("E3");
  });

  it("맞춤 연락이 없으면 비율을 비운다", () => {
    const r = summarize([mon("E1", "발송 대기")], []);
    expect(r.custom).toBeNull();
    expect(r.risks).toEqual([]);
  });
});
