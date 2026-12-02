// 로그인 세션 쿠키를 읽는 순수 함수 (서버·proxy 공용). 서명 검증은 백엔드가 매 요청마다 합니다 — 여기서는 화면 표시와
// "로그인 안 됐으면 로그인 화면으로"를 빠르게 판단하는 용도(optimistic check)로만 씁니다.
import { isRole, type Role } from "./role";

export const SESSION_COOKIE = "reax_session";
export const USER_COOKIE = "reax_user";

export type Session = { token: string; role: Role; loginId: string; exp: number };

function b64urlDecode(s: string): string {
  const pad = s + "=".repeat((4 - (s.length % 4)) % 4);
  const bin = atob(pad.replace(/-/g, "+").replace(/_/g, "/"));
  return new TextDecoder().decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
}

/** 토큰의 payload 를 읽어 만료 전이면 세션을 돌려줍니다. 형식이 깨졌거나 만료됐으면 null. */
export function parseSession(token: string | undefined, nowSeconds = Date.now() / 1000): Session | null {
  if (!token) return null;
  try {
    const [body] = token.split(".");
    const p = JSON.parse(b64urlDecode(body)) as { sub?: string; role?: string; exp?: number };
    if (!p.sub || !isRole(p.role) || typeof p.exp !== "number" || p.exp <= nowSeconds) return null;
    return { token, role: p.role, loginId: p.sub, exp: p.exp };
  } catch {
    return null;
  }
}

/** 로그인 후 돌아갈 곳은 사이트 안쪽 경로만 허용합니다 (외부 주소로 보내는 공격 방지). */
export function safeNext(next: string | null | undefined): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/login") ? next : "/";
}
