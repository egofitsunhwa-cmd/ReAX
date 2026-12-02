"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";

import { ROLE_COOKIE, isRole } from "@/lib/b/role";

/** 임시 권한 전환(로그인 연동 전). 백엔드가 X-Role 헤더로 실제 권한을 검증합니다. */
export async function setRole(role: string): Promise<void> {
  if (!isRole(role)) return;
  (await cookies()).set(ROLE_COOKIE, role, {
    path: "/",
    sameSite: "lax",
    httpOnly: true,
  });
  revalidatePath("/", "layout");
}
