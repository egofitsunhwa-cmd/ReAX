"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { parseSession, safeNext, SESSION_COOKIE, USER_COOKIE } from "@/lib/b/session-core";
import { landingFor } from "@/lib/c/role-access";

const API_URL = process.env.REAX_API_URL ?? "http://127.0.0.1:8000";

export type LoginState = { error: string } | null;

/** 아이디·비밀번호를 백엔드에서 확인하고, 토큰을 httpOnly 쿠키에 둡니다 (브라우저 스크립트는 토큰을 읽지 못합니다). */
export async function login(_prev: LoginState, form: FormData): Promise<LoginState> {
  const loginId = String(form.get("login_id") ?? "").trim();
  const password = String(form.get("password") ?? "");
  if (!loginId || !password) return { error: "아이디와 비밀번호를 입력해 주십시오." };

  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/auth/login`, {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ login_id: loginId, password }),
    });
  } catch {
    return { error: "백엔드 API 서버에 연결할 수 없습니다." };
  }
  const data = (await res.json().catch(() => null)) as {
    token?: string;
    expires_at?: number;
    user?: { name: string };
    detail?: string;
  } | null;
  if (!res.ok || !data?.token || !data.expires_at) {
    return { error: typeof data?.detail === "string" ? data.detail : "로그인하지 못했습니다." };
  }

  const jar = await cookies();
  const options = {
    path: "/",
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    expires: new Date(data.expires_at * 1000),
  };
  jar.set(SESSION_COOKIE, data.token, options);
  jar.set(USER_COOKIE, encodeURIComponent(data.user?.name ?? loginId), options);
  // C(한지원) FR-168: 돌아갈 주소가 없으면 역할의 첫 화면으로 (영업팀은 영업 인계)
  const role = parseSession(data.token)?.role;
  const next = safeNext(String(form.get("next") ?? ""));
  redirect(role ? landingFor(role, next) : next);
}

export async function logout(): Promise<void> {
  const jar = await cookies();
  jar.delete(SESSION_COOKIE);
  jar.delete(USER_COOKIE);
  redirect("/login");
}
