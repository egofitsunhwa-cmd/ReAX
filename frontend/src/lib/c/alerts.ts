// 상단바 알림에 쓰는 값. 서버 전용(bFetch). C 파트(한지원)
import { bFetch } from "@/lib/b/api";
import type { ChangeRequests } from "@/lib/c/criteria";

/**
 * 본부장이 처리할 대기 중인 연락 기준 변경 요청 수 (FR-105: 매니저가 요청하면 본부장에게 알림).
 * 상단바는 모든 화면에 있으므로 백엔드가 느리거나 실패해도 화면을 막지 않는다 — 그 경우 0.
 */
export async function pendingCriteriaRequests(): Promise<number> {
  try {
    const r = await bFetch<ChangeRequests>("/api/contact-criteria/change-requests", { params: { status: "pending" } });
    return r.pending_count;
  } catch {
    return 0;
  }
}
