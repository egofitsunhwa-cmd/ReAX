import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const bFetch = vi.hoisted(() => vi.fn());
vi.mock("@/lib/b/api", () => ({ bFetch }));

import { pendingCriteriaRequests } from "@/lib/c/alerts";

import { NotificationButton } from "./notification-button";

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("상단바 알림 버튼", () => {
  it("본부장이 아닌 역할은 시안의 고정 모양(숫자 3) 그대로", () => {
    render(<NotificationButton />);
    expect(screen.getByRole("button", { name: /알림/ })).toHaveTextContent("3");
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("본부장: 대기 중인 변경 요청이 있으면 그 수를 보여 주고 연락 기준으로 보낸다", () => {
    render(<NotificationButton pending={2} />);
    const link = screen.getByRole("link", { name: "알림 2건: 연락 기준 변경 요청" });
    expect(link).toHaveAttribute("href", "/contact-criteria");
    expect(link).toHaveTextContent("2");
  });

  it("본부장: 요청이 없으면 숫자를 보이지 않는다", () => {
    render(<NotificationButton pending={0} />);
    const link = screen.getByRole("link", { name: "알림" });
    expect(link).toHaveAttribute("href", "/contact-criteria");
    expect(link).not.toHaveTextContent(/\d/);
  });
});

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
