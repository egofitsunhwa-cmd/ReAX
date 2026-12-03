import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/b/api", () => ({ bFetch: vi.fn() }));

import { FunnelTile, stepRate } from "./sales-lead-funnel";

describe("대시보드 '영업 리드' 퍼널 (화면 점검 12-03)", () => {
  afterEach(cleanup);

  it("넘김 → 대응 → 결과 입력 세 단계를 건수와 앞 단계 대비 비율로 보여 준다", () => {
    render(<FunnelTile funnel={{ handed: 20, responded: 15, entered: 6 }} />);
    const text = screen.getByLabelText("영업 리드 퍼널").textContent;
    expect(text).toContain("넘김20건");
    expect(text).toContain("대응15건 · 75%");
    expect(text).toContain("결과 입력6건 · 40%");
    expect(screen.getByRole("link", { name: "영업 인계 →" }).getAttribute("href")).toBe("/sales");
  });

  it("숫자를 못 받으면 안내 문구를 보여 준다", () => {
    render(<FunnelTile funnel={null} />);
    expect(screen.getByText("영업 숫자를 불러오지 못했습니다.")).toBeTruthy();
  });

  it("앞 단계가 0이면 비율은 0%", () => {
    expect(stepRate(0, 0)).toBe(0);
    expect(stepRate(1, 3)).toBe(33);
  });
});
