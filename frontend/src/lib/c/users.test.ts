import { describe, expect, it } from "vitest";

import { PERMISSIONS } from "./permissions";
import { canChangeRole, shortTime, type UserRow } from "./users";

const u = (over: Partial<UserRow> = {}): UserRow => ({
  login_id: "ops.lee", name: "이운영", role: "ops", role_label: "행사 운영 매니저", active: true, last_login_at: null, ...over,
});

describe("H-12 사용자 목록 · 역할 바꾸기 (FR-167)", () => {
  it("내 계정과 꺼진 계정에는 역할 바꾸기를 보여 주지 않는다", () => {
    expect(canChangeRole("head.kim", u())).toBe(true);
    expect(canChangeRole("ops.lee", u())).toBe(false);
    expect(canChangeRole("head.kim", u({ active: false }))).toBe(false);
  });

  it("마지막 접속은 한국 시간 MM.DD HH:mm, 없으면 -", () => {
    expect(shortTime("2026-12-01T00:12:00Z")).toBe("12.01 09:12");
    expect(shortTime(null)).toBe("-");
    expect(shortTime("nope")).toBe("-");
  });

  it("권한 표: 역할 바꾸기는 본부장·매니저만 (권한정책 v0.9 4.1)", () => {
    const row = PERMISSIONS.find((p) => p.feature.includes("역할 바꾸기"))!;
    expect([row.access.head.level, row.access.ops.level, row.access.sales.level]).toEqual(["yes", "yes", "no"]);
  });
});
