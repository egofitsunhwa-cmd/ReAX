// 권한 상수·타입 (클라이언트에서도 씁니다). 쿠키를 읽는 getRole 은 서버 전용이라 role-server.ts 에 있습니다.
// 로그인(팀 공용 인증)이 붙기 전까지의 임시 권한: 쿠키의 역할을 서버가 백엔드 호출 때 X-Role 헤더로 보냅니다.
export type Role = "head" | "ops" | "sales";
export const ROLES: Role[] = ["head", "ops", "sales"];
export const ROLE_LABEL: Record<Role, string> = {
  head: "본부장",
  ops: "운영 매니저",
  sales: "영업팀장",
};
export const ROLE_USER: Record<Role, string> = {
  head: "김본부 (가상)",
  ops: "이운영 (가상)",
  sales: "박영업 (가상)",
};
export const ROLE_COOKIE = "reax_role";

export function isRole(v: unknown): v is Role {
  return v === "head" || v === "ops" || v === "sales";
}
