"use server";

// C(한지원) FR-167 역할 바꾸기. 본부장·매니저만 (권한정책 v0.9 4.1), 최종 검증은 백엔드 (NFR-007).
import { revalidatePath } from "next/cache";

import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { isRole } from "@/lib/b/role";
import { getRole } from "@/lib/b/role-server";
import type { UserRow } from "@/lib/c/users";

export type ChangeResult = { ok: true; user: UserRow } | { ok: false; message: string };

export async function changeRole(loginId: string, role: string, reason: string): Promise<ChangeResult> {
  if ((await getRole()) === "sales") return { ok: false, message: "이 권한으로는 할 수 없습니다." };
  if (!isRole(role)) return { ok: false, message: "역할을 골라 주세요." };
  try {
    const user = await bFetch<UserRow>(`/api/users/${encodeURIComponent(loginId)}/role`, {
      method: "PUT",
      body: { role, reason: reason.trim() || null },
    });
    revalidatePath("/users");
    return { ok: true, user };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("역할 바꾸기 오류", e);
    return { ok: false, message: errorText(e) };
  }
}
