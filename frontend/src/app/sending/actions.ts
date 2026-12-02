"use server";

// 발송 일정 서버 함수. 가상 발송·알림 점검은 본부장·운영 매니저, 승인 취소는 본부장 (백엔드가 최종 확인).
import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";

import type { SendItem, SimulateResult } from "./types";

type Result<T> = { ok: true; data: T } | { ok: false; message: string };

async function run<T>(fn: () => Promise<T>): Promise<Result<T>> {
  try {
    return { ok: true, data: await fn() };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("서버 액션 오류", e);
    return { ok: false, message: errorText(e) };
  }
}

const DENIED = { ok: false, message: "이 권한으로는 할 수 없습니다." } as const;
const isStaff = async () => (await getRole()) !== "sales";

export async function fetchItems(scope: {
  day: string; kind: string; eventId?: string | null; issueDate?: string | null;
}): Promise<Result<SendItem[]>> {
  if (!(await isStaff())) return DENIED;
  return run(() => bFetch<SendItem[]>("/api/sending/items", {
    params: { day: scope.day, kind: scope.kind, event_id: scope.eventId, issue_date: scope.issueDate },
  }));
}

export async function runSimulation(): Promise<Result<SimulateResult>> {
  if (!(await isStaff())) return DENIED;
  return run(() => bFetch<SimulateResult>("/api/sending/simulate", { method: "POST", body: {} }));
}

export async function runAlerts(): Promise<Result<{ created: number }>> {
  if (!(await isStaff())) return DENIED;
  return run(() => bFetch<{ created: number }>("/api/sending/alerts/run", { method: "POST" }));
}

/** FR-116 본부장이 '보냄' 전 승인을 취소 → 승인 대기로 */
export async function cancelApproval(draftId: number, reason: string): Promise<Result<unknown>> {
  if ((await getRole()) !== "head") return DENIED;
  return run(() => bFetch(`/api/approvals/${draftId}/cancel`, { method: "POST", body: { reason } }));
}
