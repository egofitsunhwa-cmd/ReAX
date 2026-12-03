import { describe, expect, it } from "vitest";

import { delegationBadge, type DelegationLite } from "./delegation-badge";

describe("사용자 목록 승인 맡김 표시 (FR-112·115)", () => {
  const d = (over: Partial<DelegationLite> = {}): DelegationLite => ({
    delegate: "ops.lee", kind_labels: ["감사 메일"], include_individual: false, start_date: "2026-12-03", end_date: "2026-12-05", active: true, ...over,
  });
  const ops = { login_id: "ops.lee", role: "ops" as const, active: true };
  it("맡은 매니저에게 기간과 메일 종류를 보여 준다", () => {
    expect(delegationBadge(ops, [d()])).toBe("승인 맡음 · 12.03~12.05 · 감사 메일");
    expect(delegationBadge(ops, [d({ delegate: null, include_individual: true })])).toBe("승인 맡음 · 12.03~12.05 · 감사 메일 (한 통씩 포함)");
  });
  it("다른 사람에게 맡겼거나, 끝났거나, 매니저가 아니면 표시하지 않는다", () => {
    expect(delegationBadge(ops, [d({ delegate: "ops.kim" })])).toBeNull();
    expect(delegationBadge(ops, [d({ active: false })])).toBeNull();
    expect(delegationBadge({ ...ops, role: "sales" }, [d({ delegate: null })])).toBeNull();
  });
});
