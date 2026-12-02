import { describe, expect, it } from "vitest";

import { canSeeMenu, canVisit, landingFor, ROLE_HOME } from "./role-access";

describe("역할별 화면 (FR-168)", () => {
  it("영업팀은 메일·승인·설정·데이터 등록·현장 메모 화면에 못 들어간다", () => {
    for (const p of ["/drafts", "/approvals", "/schedule", "/contact-criteria", "/users", "/import", "/field-notes", "/field-notes/mobile", "/events", "/interests"])
      expect(canVisit("sales", p)).toBe(false);
    for (const p of ["/", "/sales", "/participants", "/participants/abc"]) expect(canVisit("sales", p)).toBe(true);
  });

  it("매니저·본부장은 모든 화면에 들어간다", () => {
    for (const role of ["head", "ops"] as const)
      for (const p of ["/drafts", "/users", "/import", "/sales", "/participants"]) expect(canVisit(role, p)).toBe(true);
  });

  it("비슷한 이름의 다른 주소는 막지 않는다", () => {
    expect(canVisit("sales", "/users-guide")).toBe(true);
    expect(canVisit("sales", "/eventsx")).toBe(true);
  });

  it("메뉴는 역할에 맞게 보인다", () => {
    expect(canSeeMenu("sales", "메일 초안")).toBe(false);
    expect(canSeeMenu("sales", "영업 인계")).toBe(true);
    expect(canSeeMenu("sales", "대시보드")).toBe(true);
    expect(canSeeMenu("ops", "사용자·권한")).toBe(true);
  });

  it("로그인 뒤 첫 화면: 본부장은 승인 큐, 매니저는 대시보드, 영업팀은 영업 인계, 못 들어가는 주소면 첫 화면", () => {
    expect(ROLE_HOME.sales).toBe("/sales");
    expect(landingFor("sales", "/")).toBe("/sales");
    expect(landingFor("sales", "/drafts?event=E01")).toBe("/sales");
    expect(landingFor("sales", "/participants/abc")).toBe("/participants/abc");
    expect(ROLE_HOME.head).toBe("/approvals");
    expect(landingFor("head", "/")).toBe("/approvals");
    expect(landingFor("ops", "/")).toBe("/");
    expect(landingFor("head", "/users")).toBe("/users");
    expect(landingFor("ops", "/drafts")).toBe("/drafts");
  });
});
