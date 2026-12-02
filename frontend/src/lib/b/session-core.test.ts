import { describe, expect, it } from "vitest";

import { parseSession, safeNext } from "./session-core";

const b64 = (o: object) => Buffer.from(JSON.stringify(o)).toString("base64url");
const token = (o: object) => `${b64(o)}.sig`;
const NOW = 1_000_000;

describe("parseSession", () => {
  it("만료 전 토큰에서 역할과 아이디를 읽는다", () => {
    expect(parseSession(token({ sub: "head.kim", role: "head", exp: NOW + 60 }), NOW)).toMatchObject({ role: "head", loginId: "head.kim" });
  });
  it("만료됐거나 형식이 깨졌거나 모르는 역할이면 null", () => {
    expect(parseSession(token({ sub: "a", role: "head", exp: NOW - 1 }), NOW)).toBeNull();
    expect(parseSession(token({ sub: "a", role: "admin", exp: NOW + 60 }), NOW)).toBeNull();
    expect(parseSession("garbage", NOW)).toBeNull();
    expect(parseSession(undefined, NOW)).toBeNull();
    expect(parseSession(token({ role: "ops", exp: NOW + 60 }), NOW)).toBeNull();
  });
});

describe("safeNext", () => {
  it("사이트 안쪽 경로만 허용한다", () => {
    expect(safeNext("/drafts?event=E01")).toBe("/drafts?event=E01");
    expect(safeNext("https://evil.example")).toBe("/");
    expect(safeNext("//evil.example")).toBe("/");
    expect(safeNext("/login")).toBe("/");
    expect(safeNext(null)).toBe("/");
  });
});
