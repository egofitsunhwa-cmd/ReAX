import { beforeEach, describe, expect, it, vi } from "vitest";

const bFetch = vi.hoisted(() => vi.fn());
vi.mock("@/lib/b/api", () => ({ bFetch }));

import { pendingCriteriaRequests } from "@/lib/c/alerts";

beforeEach(() => vi.clearAllMocks());

describe("대기 중인 변경 요청 수", () => {
  it("대기 중인 요청만 센다 (status=pending 으로 부른다)", async () => {
    bFetch.mockResolvedValue({ pending_count: 4, requests: [] });
    await expect(pendingCriteriaRequests()).resolves.toBe(4);
    expect(bFetch).toHaveBeenCalledWith("/api/contact-criteria/change-requests", { params: { status: "pending" } });
  });

  it("백엔드가 실패해도 화면을 막지 않고 0", async () => {
    bFetch.mockRejectedValue(new Error("연결할 수 없습니다"));
    await expect(pendingCriteriaRequests()).resolves.toBe(0);
  });
});
