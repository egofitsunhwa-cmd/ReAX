"use server";

import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";
import type { Handoff, StatusChange } from "@/lib/c/types";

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
const isTeam = async () => (await getRole()) !== "sales";
const isSales = async () => (await getRole()) === "sales";

/** FR-214 매니저·본부장이 놓친 건에 '영업팀 요청' */
export async function requestSalesTeam(handoffId: number, note: string): Promise<Result<Handoff>> {
  if (!(await isTeam())) return DENIED;
  return run(() =>
    bFetch<Handoff>(`/api/sales/handoffs/${handoffId}/status`, {
      method: "PATCH",
      body: { status: "영업팀 요청", note: note.trim() || null },
    }),
  );
}

/** 영업팀이 영업 후보를 맡기 */
export async function takeCandidate(participantId: string, eventId: string): Promise<Result<Handoff>> {
  if (!(await isSales())) return DENIED;
  return run(() =>
    bFetch<Handoff>("/api/sales/candidates/take", {
      method: "POST",
      body: { participant_id: participantId, event_id: eventId },
    }),
  );
}

/** 매니저 판단으로 넘기기 (요구사항 밖 추가) — 이유 필수 */
export async function handOver(participantId: string, eventId: string, reason: string): Promise<Result<Handoff>> {
  if (!(await isTeam())) return DENIED;
  if (!reason.trim()) return { ok: false, message: "넘기는 이유를 적어 주세요." };
  return run(() =>
    bFetch<Handoff>("/api/sales/handoffs/manual", {
      method: "POST",
      body: { participant_id: participantId, event_id: eventId, reason },
    }),
  );
}

/** FR-141 상태 변경 이력 */
export async function fetchStatusHistory(handoffId: number): Promise<Result<StatusChange[]>> {
  return run(() => bFetch<StatusChange[]>(`/api/sales/handoffs/${handoffId}/status-history`));
}
