import { describe, expect, it } from "vitest";

import { PERMISSIONS } from "./permissions";
import { shortTime } from "./users";

describe("H-12 사용자 목록 (FR-167)", () => {
  it("마지막 접속은 한국 시간 MM.DD HH:mm, 없으면 -", () => {
    expect(shortTime("2026-12-01T00:12:00Z")).toBe("12.01 09:12");
    expect(shortTime(null)).toBe("-");
    expect(shortTime("nope")).toBe("-");
  });

  it("권한 표: 사용자 목록은 본부장·매니저만 본다 (권한정책 v0.9 4.1)", () => {
    expect(PERMISSIONS.some((p) => p.feature.includes("역할 바꾸기"))).toBe(false);
    const row = PERMISSIONS.find((p) => p.feature === "사용자 목록 보기")!;
    expect([row.access.head.level, row.access.ops.level, row.access.sales.level]).toEqual(["yes", "yes", "no"]);
  });
});
