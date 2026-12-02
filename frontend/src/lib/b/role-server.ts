// 서버 전용: 로그인 세션(쿠키)에서 역할·사용자를 읽습니다. 쿠키는 httpOnly 라 브라우저 스크립트는 읽지 못합니다.
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { connection } from "next/server";

import type { Role } from "./role";
import { parseSession, SESSION_COOKIE, USER_COOKIE, type Session } from "./session-core";

export async function getSession(): Promise<Session | null> {
  await connection(); // 만료 시각 비교에 현재 시각을 쓰므로 요청할 때마다 계산합니다.
  return parseSession((await cookies()).get(SESSION_COOKIE)?.value);
}

/** 로그인한 역할. 로그인이 안 됐거나 만료됐으면 로그인 화면으로 보냅니다. */
export async function getRole(): Promise<Role> {
  const s = await getSession();
  if (!s) redirect("/login");
  return s.role;
}

/** 사이드바에 보일 이름 ("김본부"). 쿠키에 없으면 로그인 아이디. */
export async function getUserName(): Promise<string> {
  const s = await getSession();
  const name = (await cookies()).get(USER_COOKIE)?.value;
  return name ? decodeURIComponent(name) : (s?.loginId ?? "");
}

/** 백엔드 호출에 쓸 토큰 (서버에서만). */
export async function getToken(): Promise<string | null> {
  return (await getSession())?.token ?? null;
}
