// 서버 전용: 요청 쿠키에서 역할을 읽습니다. 인증이 붙으면 이 파일(getRole)과 api.ts 의 헤더 생성만 바꿉니다.
import { cookies } from "next/headers";

import { ROLE_COOKIE, isRole, type Role } from "./role";

/** 기본값은 본부장 — 기존 화면(사이드바)이 본부장으로 표시되어 있다. */
export async function getRole(): Promise<Role> {
  const v = (await cookies()).get(ROLE_COOKIE)?.value;
  return isRole(v) ? v : "head";
}
