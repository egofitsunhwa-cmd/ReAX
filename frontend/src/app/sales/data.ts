import { ApiError, bFetch, errorText } from "@/lib/b/api";
import type { Role } from "@/lib/b/role";
import type { FollowUp, Handoff, InquiryReport, Lead } from "@/lib/c/types";

export type SalesData = {
  handoffs: Handoff[];
  candidates: Lead[];
  /** FR-143 인계 누락 — 본부장·매니저만 (영업팀은 null) */
  missing: Lead[] | null;
  followUps: FollowUp[];
  inquiries: InquiryReport | null;
  /** 서버 기준 오늘 (시연에서는 기준일). 못 받으면 브라우저 날짜 */
  today?: string;
};

export type SalesResult = { ok: true; data: SalesData } | { ok: false; message: string };

/** 영업 인계 화면 데이터. 문의 실적은 따로 실패해도 나머지는 보인다. */
export async function loadSales(role: Role): Promise<SalesResult> {
  try {
    const [handoffs, candidates, missing, followUps, inquiries, today] = await Promise.all([
      bFetch<Handoff[]>("/api/sales/handoffs"),
      bFetch<Lead[]>("/api/sales/candidates"),
      role === "sales" ? Promise.resolve(null) : bFetch<Lead[]>("/api/sales/missing"),
      bFetch<FollowUp[]>("/api/sales/follow-ups"),
      bFetch<InquiryReport>("/api/reports/inquiries").catch(() => null),
      bFetch<{ as_of: string }>("/api/sales/today").then((r) => r.as_of).catch(() => undefined),
    ]);
    return { ok: true, data: { handoffs, candidates, missing, followUps, inquiries, today } };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("영업 인계 조회 오류", e);
    return { ok: false, message: errorText(e) };
  }
}
