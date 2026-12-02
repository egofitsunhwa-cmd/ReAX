import { describe, expect, it } from "vitest";

import { PERMISSIONS } from "./permissions";

describe("H-12 권한 표 (FR-167·168)", () => {
  it("담당자가 없는 요구사항(FR-171·172·174)은 넣지 않는다", () => {
    const reqs = PERMISSIONS.map((p) => p.req).join(" ");
    for (const id of ["FR-171", "FR-172", "FR-174", "FR-166", "FR-178"]) expect(reqs).not.toContain(id);
  });

  it("모든 줄에 세 역할의 권한과 담당자가 있다", () => {
    for (const p of PERMISSIONS) {
      expect(Object.keys(p.access).sort()).toEqual(["head", "ops", "sales"]);
      expect(p.owner).not.toBe("");
    }
  });

  it("권한정책 v0.9: 영업 결과 입력은 영업팀장만, 연락 기준은 본부장만 바꾼다", () => {
    const result = PERMISSIONS.find((p) => p.req.includes("FR-176"))!;
    expect([result.access.head.level, result.access.ops.level, result.access.sales.level]).toEqual(["no", "no", "yes"]);
    const rules = PERMISSIONS.find((p) => p.req.includes("FR-105"))!;
    expect([rules.access.head.level, rules.access.ops.level, rules.access.sales.level]).toEqual(["yes", "partial", "no"]);
  });
});
