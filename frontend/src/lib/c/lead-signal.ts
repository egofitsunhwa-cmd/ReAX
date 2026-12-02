// C(한지원) 참가자 한 명의 영업 신호 — 참가자 상세(H-05) '영업 신호' 카드용. 서버에서만 호출합니다.
import { bFetch } from "@/lib/b/api";

import { rankOf, type Handoff, type Lead } from "./types";

export type LeadSignal = {
  stage: "인계" | "후보";
  lead_types: string[];
  basis: string[];
  priority: string;
  due_date: string | null;
  status: string | null;
};

/** 이미 넘어갔으면 인계 건, 아니면 참석한 행사들의 영업 후보 중 가장 높은 순위. 없거나 볼 수 없으면 null. */
export async function loadLeadSignal(participantId: string, eventIds: string[]): Promise<LeadSignal | null> {
  try {
    const handed = (await bFetch<Handoff[]>("/api/sales/handoffs"))
      .filter((h) => h.participant_id === participantId)
      .sort((a, b) => rankOf(a.priority) - rankOf(b.priority))[0];
    if (handed)
      return {
        stage: "인계",
        lead_types: handed.lead_types,
        basis: handed.basis ?? [],
        priority: handed.priority,
        due_date: handed.due_date,
        status: handed.status,
      };
    const lists = await Promise.all(
      eventIds.map((e) => bFetch<Lead[]>("/api/sales/candidates", { params: { event_id: e } }).catch(() => [] as Lead[])),
    );
    const cand = lists
      .flat()
      .filter((c) => c.participant_id === participantId)
      .sort((a, b) => rankOf(a.priority) - rankOf(b.priority))[0];
    return cand
      ? { stage: "후보", lead_types: cand.lead_types, basis: cand.basis, priority: cand.priority, due_date: null, status: null }
      : null;
  } catch {
    return null;
  }
}
