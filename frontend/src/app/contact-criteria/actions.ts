"use server";

import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";
import type { ChangeRequest, CriteriaHistory, CriterionValue } from "@/lib/c/criteria";

type Result<T> = { ok: true; data: T } | { ok: false; message: string };

async function run<T>(fn: () => Promise<T>): Promise<Result<T>> {
  try {
    return { ok: true, data: await fn() };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("서버 액션 오류", e);
    return { ok: false, message: errorText(e) };
  }
}

// 서버 함수는 직접 POST 로도 호출될 수 있으므로 권한을 여기서도 확인합니다 (백엔드가 최종 검증).
const DENIED = { ok: false, message: "이 권한으로는 할 수 없습니다." } as const;
const NEED_REASON = { ok: false, message: "바꾸는 이유를 적어 주십시오." } as const;

export type SaveOutcome = {
  /** 본부장은 'applied', 매니저는 'requested' */
  mode: "applied" | "requested";
  done: string[];
  failed: { key: string; label: string; message: string }[];
};

/**
 * 고친 값 저장. 본부장은 바로 바뀌고(FR-105 ①), 매니저는 변경 요청이 본부장에게 간다.
 * 항목마다 값 검사를 백엔드가 하므로 일부만 실패할 수 있다 — 실패한 항목은 화면에 남는다.
 */
export async function saveCriteria(
  changes: { key: string; label: string; value: CriterionValue }[],
  reason: string,
): Promise<Result<SaveOutcome>> {
  const role = await getRole();
  if (role === "sales") return DENIED;
  if (!reason.trim()) return NEED_REASON;
  const mode = role === "head" ? "applied" : "requested";
  const outcome: SaveOutcome = { mode, done: [], failed: [] };
  for (const c of changes) {
    const r = await run(() =>
      role === "head"
        ? bFetch(`/api/contact-criteria/${encodeURIComponent(c.key)}`, { method: "PUT", body: { value: c.value, reason } })
        : bFetch(`/api/contact-criteria/${encodeURIComponent(c.key)}/change-requests`, {
            method: "POST",
            body: { value: c.value, reason },
          }),
    );
    if (r.ok) outcome.done.push(c.label);
    else outcome.failed.push({ key: c.key, label: c.label, message: r.message });
  }
  return { ok: true, data: outcome };
}

/** 항목마다 '처음 값으로 되돌리기' (본부장, 이유 필수) */
export async function resetCriterion(key: string, reason: string): Promise<Result<unknown>> {
  if ((await getRole()) !== "head") return DENIED;
  if (!reason.trim()) return NEED_REASON;
  return run(() => bFetch(`/api/contact-criteria/${encodeURIComponent(key)}/reset`, { method: "POST", body: { reason } }));
}

/** 매니저 변경 요청 적용·반려 (본부장). 반려는 이유가 꼭 있어야 한다 */
export async function decideRequest(id: number, apply: boolean, note: string): Promise<Result<ChangeRequest>> {
  if ((await getRole()) !== "head") return DENIED;
  if (!apply && !note.trim()) return { ok: false, message: "반려 이유를 적어 주십시오." };
  return run(() =>
    bFetch<ChangeRequest>(`/api/contact-criteria/change-requests/${id}/${apply ? "apply" : "reject"}`, {
      method: "POST",
      body: { note: note.trim() || null },
    }),
  );
}

/** 변경 이력 (FR-105 ④) */
export async function fetchCriteriaHistory(): Promise<Result<CriteriaHistory[]>> {
  if ((await getRole()) === "sales") return DENIED;
  return run(() => bFetch<CriteriaHistory[]>("/api/contact-criteria/history"));
}
