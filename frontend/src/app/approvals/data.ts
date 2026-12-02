// 서버 전용: 승인 큐 화면이 처음 열릴 때 읽는 데이터 (백엔드 backend/app/workflows/).
import { bFetch, errorText } from "@/lib/b/api";

import type { ApprovalLog, Permissions, Queue } from "./types";

export type QueueData = { queue: Queue; perms: Permissions; logs: ApprovalLog[] };

export async function loadQueue(): Promise<{ ok: true; data: QueueData } | { ok: false; message: string }> {
  try {
    const [queue, perms, logs] = await Promise.all([
      bFetch<Queue>("/api/approvals"),
      bFetch<Permissions>("/api/approvals/permissions"),
      bFetch<ApprovalLog[]>("/api/approvals/logs", { params: { limit: 15 } }),
    ]);
    return { ok: true, data: { queue, perms, logs } };
  } catch (e) {
    return { ok: false, message: errorText(e) };
  }
}
