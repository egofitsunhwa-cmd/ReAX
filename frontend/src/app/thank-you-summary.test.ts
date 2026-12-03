import { describe, expect, it } from "vitest";

import type { ThankYouSendSummary } from "@/lib/b/types";

import { completionKpi, rowState } from "./thank-you-summary";

const event = (over: Partial<ThankYouSendSummary["events"][number]> = {}) => ({
  event_id: "E01", name: "행사", event_date: "2026-07-09", due: true, scheduled_send_at: "2026-07-10T09:00:00+09:00",
  target: 80, sent: 14, unsent: 66, delayed: 0, missing: 0, excluded: 0, ...over,
});

describe("대시보드 감사 메일 지표", () => {
  it("후속 연락 완료율은 감사 메일 발송률이고 미발송률을 함께 보여 준다", () => {
    const data = { as_of: "2026-10-01", events: [], total: { target: 80, sent: 14, unsent: 66, delayed: 60, missing: 0, sent_rate: 18, unsent_rate: 82 } };
    expect(completionKpi({ ok: true, data })).toEqual({ value: "18%", sub: "감사 메일 발송 14/80 · 미발송 82% (66건)" });
    expect(completionKpi({ ok: true, data: { ...data, total: { ...data.total, target: 0, sent_rate: null, unsent_rate: null } } }).value).toBe("—");
    expect(completionKpi({ ok: false, message: "x" }).value).toBe("—");
  });

  it("행사별 상태는 누락 → 지연 → 미발송 → 완료 순으로 정한다", () => {
    expect(rowState(event({ missing: 1, delayed: 3 })).label).toBe("누락");
    expect(rowState(event({ delayed: 3 })).label).toBe("지연");
    expect(rowState(event()).label).toBe("미발송");
    expect(rowState(event({ sent: 80, unsent: 0 })).label).toBe("완료");
    expect(rowState(event({ due: false })).label).toBe("예정 전");
    expect(rowState(event({ past_sent_on: "2026-07-12", past_lag_days: 3, unsent: 0 })).label).toBe("과거 발송 +3일");
  });
});
