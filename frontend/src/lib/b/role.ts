// 권한 상수·타입 (클라이언트에서도 씁니다). 쿠키를 읽는 getRole 은 서버 전용이라 role-server.ts 에 있습니다.
// 역할은 로그인 세션에서 오고, 백엔드가 매 요청마다 토큰으로 검증합니다 (role-server.ts).
export type Role = "head" | "ops" | "sales";
export const ROLES: Role[] = ["head", "ops", "sales"];
export const ROLE_LABEL: Record<Role, string> = {
  head: "본부장",
  ops: "운영 매니저",
  sales: "영업팀장",
};
export const ROLE_FULL: Record<Role, string> = {
  head: "마케팅본부장",
  ops: "행사 운영 매니저",
  sales: "영업팀장",
};

export function isRole(v: unknown): v is Role {
  return v === "head" || v === "ops" || v === "sales";
}
