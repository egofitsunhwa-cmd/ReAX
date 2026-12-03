"use server";

import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";
import {
  NEEDS_FOLLOW_UP,
  OUTCOME_TO_STATUS,
  type Handoff,
  type HandoffDetail,
  type Packet,
  type ResultInput,
  type SalesResultRow,
  type StatusChange,
} from "@/lib/c/types";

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
  if (!reason.trim()) return { ok: false, message: "넘기는 이유를 적어 주십시오." };
  return run(() =>
    bFetch<Handoff>("/api/sales/handoffs/manual", {
      method: "POST",
      body: { participant_id: participantId, event_id: eventId, reason },
    }),
  );
}

/** FR-140·141 영업팀장 연락 결과 입력 — 결과에 따라 상태가 바뀐다 (종료는 이유, 보류는 다시 연락할 날 필수) */
export async function addResult(handoffId: number, input: ResultInput): Promise<Result<{ id: number; status_after: string }>> {
  if (!(await isSales())) return DENIED;
  const status = OUTCOME_TO_STATUS[input.outcome];
  if (!status) return { ok: false, message: "결과를 골라 주십시오." };
  if (!input.contacted_at) return { ok: false, message: "연락한 날을 적어 주십시오." };
  if (status === "종료" && !input.memo.trim()) return { ok: false, message: "종료하는 이유를 메모에 적어 주십시오." };
  if ((status === "보류" || NEEDS_FOLLOW_UP.includes(input.outcome)) && !input.follow_up_date)
    return { ok: false, message: "다시 연락할 날을 적어 주십시오." };
  return run(() =>
    bFetch<{ id: number; status_after: string }>(`/api/sales/handoffs/${handoffId}/results`, {
      method: "POST",
      body: {
        outcome: input.outcome,
        contacted_at: input.contacted_at,
        method: input.method,
        memo: input.memo.trim() || null,
        follow_up_date: status !== "종료" && input.follow_up_date ? input.follow_up_date : null,
      },
    }),
  );
}

/** FR-141 상태 변경 이력 */
export async function fetchStatusHistory(handoffId: number): Promise<Result<StatusChange[]>> {
  return run(() => bFetch<StatusChange[]>(`/api/sales/handoffs/${handoffId}/status-history`));
}

/** 인계 상세: FR-138 전달 묶음 + FR-144 연락 결과(역할별, 백엔드가 거름) + FR-141 상태 이력 */
export async function fetchHandoffDetail(handoffId: number): Promise<Result<HandoffDetail>> {
  const sales = await isSales();
  return run(async () => {
    const [handoff, results, history] = await Promise.all([
      bFetch<Handoff & { packet: Packet }>(`/api/sales/handoffs/${handoffId}`),
      bFetch<SalesResultRow[]>(`/api/sales/handoffs/${handoffId}/results`),
      bFetch<StatusChange[]>(`/api/sales/handoffs/${handoffId}/status-history`),
    ]);
    // 연락처(이메일)는 연락할 사람인 영업팀장에게만 보냅니다 — 매니저·본부장 화면에는 보내지 않습니다 (플로우 점검 12-03)
    if (sales) return { handoff, results, history };
    const { 이메일: _omit, ...person } = handoff.packet?.["참가자"] ?? {};
    void _omit;
    return { handoff: { ...handoff, packet: { ...handoff.packet, 참가자: person } }, results, history };
  });
}

type Many = { ok: true; data: { done: number; failed: string[] } } | { ok: false; message: string };

/** 여러 건에 한 번에 '영업팀 요청' (화면 점검 12-03: 체크박스 일괄). 실패한 건은 이유를 모아 돌려준다 */
export async function requestSalesTeamMany(handoffIds: number[], note: string): Promise<Many> {
  if (!(await isTeam())) return DENIED;
  const failed: string[] = [];
  for (const id of handoffIds) {
    const r = await requestSalesTeam(id, note);
    if (!r.ok) failed.push(r.message);
  }
  return { ok: true, data: { done: handoffIds.length - failed.length, failed } };
}

/** 영업팀이 영업 후보 여러 명을 한 번에 맡기 */
export async function takeCandidates(items: { participantId: string; eventId: string }[]): Promise<Many> {
  if (!(await isSales())) return DENIED;
  const failed: string[] = [];
  for (const it of items) {
    const r = await takeCandidate(it.participantId, it.eventId);
    if (!r.ok) failed.push(r.message);
  }
  return { ok: true, data: { done: items.length - failed.length, failed } };
}
