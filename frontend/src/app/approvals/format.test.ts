import { describe, expect, it } from "vitest";

import { ago, dueDetail, groupLogs } from "./format";
import type { QueueItem } from "./types";

const item = (over: Partial<QueueItem>) => ({ scheduled_send_at: null, ...over }) as QueueItem;

describe("승인 큐 표시 도우미", () => {
  it("기한: 예정 시각과 며칠 지났는지", () => {
    expect(dueDetail(item({ scheduled_send_at: "2026-07-10T09:00:00+09:00" }), "2026-07-13")).toBe("07.10 09:00 예정 · 3일 지남");
    expect(dueDetail(item({ scheduled_send_at: "2026-07-10T09:00:00+09:00" }), "2026-07-09")).toBe("07.10 09:00 예정");
    expect(dueDetail(item({}), "2026-07-09")).toBeNull();
  });

  it("요청 뒤 지난 시간", () => {
    const now = "2026-12-03T03:00:00Z";
    expect(ago("2026-12-03T02:55:00Z", now)).toBe("5분 전");
    expect(ago("2026-12-02T22:00:00Z", now)).toBe("5시간 전");
    expect(ago("2026-11-30T03:00:00Z", now)).toBe("3일 전");
  });

  it("승인 이력: 같은 때 같은 사람이 같은 메일로 한 일은 한 줄로", () => {
    const log = (id: number, over = {}) => ({ id, action: "approve", actor: "head.kim", kind_label: "2주 글", subject: "10월 레터",
      note: "묶음 승인", created_at: "2026-12-02T22:30:10+09:00", ...over });
    const g = groupLogs([log(1), log(2), log(3), log(4, { action: "request", actor: "ops.lee" }), log(5)]);
    expect(g.map((x) => x.items.length)).toEqual([3, 1, 1]);
  });
});
