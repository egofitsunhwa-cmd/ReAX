// 서버 전용: 승인 큐 화면이 처음 열릴 때 읽는 데이터 (백엔드 backend/app/workflows/).
import { bFetch, errorText } from "@/lib/b/api";

import type { ApprovalLog, Delegate, Delegation, Permissions, Queue } from "./types";

/** now: 서버가 읽은 시각 (요청 뒤 지난 시간 표시용 — 화면 기준일 as_of 는 데모 날짜일 수 있어 따로 둔다) */
export type QueueData = {
  queue: Queue; perms: Permissions; logs: ApprovalLog[]; delegations: Delegation[];
  /** 맡길 사람 목록 (본부장만 받는다. 운영 매니저·옛 서버는 빈 목록) */
  delegates: Delegate[];
  now: string;
};

export async function loadQueue(): Promise<{ ok: true; data: QueueData } | { ok: false; message: string }> {
  try {
    const [queue, perms, logs, delegations] = await Promise.all([
      bFetch<Queue>("/api/approvals"),
      bFetch<Permissions>("/api/approvals/permissions"),
      bFetch<ApprovalLog[]>("/api/approvals/logs", { params: { limit: 60 } }),
      bFetch<Delegation[]>("/api/approvals/delegations"),
    ]);
    const delegates = perms.role === "head"
      ? await bFetch<Delegate[]>("/api/approvals/delegates").catch(() => [] as Delegate[])
      : [];
    return { ok: true, data: { queue, perms, logs, delegations, delegates, now: new Date().toISOString() } };
  } catch (e) {
    return { ok: false, message: errorText(e) };
  }
}
