// 서버 전용: 대시보드의 후속 연락 완료율(감사 메일 발송률)과 "감사 메일 지연·누락" 카드 값을 읽습니다. (FR-062·063·155)
import { ApiError, bFetch } from "@/lib/b/api";
import type { ThankYouSendSummary } from "@/lib/b/types";

export type ThankYouSummaryResult = { ok: true; data: ThankYouSendSummary } | { ok: false; message: string };

export async function loadThankYouSummary(): Promise<ThankYouSummaryResult> {
  try {
    return { ok: true, data: await bFetch<ThankYouSendSummary>("/api/thank-you/summary") };
  } catch (e) {
    if (e instanceof ApiError && e.status === 403)
      return { ok: false, message: "이 권한으로는 볼 수 없습니다. 본부장·운영 매니저 권한이 필요합니다." };
    return { ok: false, message: "감사 메일 현황을 불러오지 못했습니다." };
  }
}

/** 후속 연락 완료율 KPI 문구. 후속 연락 = 감사 메일: 발송률과 미발송률을 함께 보여 줍니다. */
export function completionKpi(s: ThankYouSummaryResult): { value: string; sub: string } {
  if (!s.ok) return { value: "—", sub: "" };
  const t = s.data.total;
  if (t.sent_rate === null) return { value: "—", sub: "발송 예정이 지난 감사 메일이 없습니다" };
  return {
    value: `${t.sent_rate}%`,
    sub: `감사 메일 발송 ${t.sent}/${t.target} · 미발송 ${t.unsent_rate}% (${t.unsent}건)${t.past_sent ? ` · 과거 발송 기록 ${t.past_sent}건 포함` : ""}`,
  };
}

export type RowState = { label: string; tone: "danger" | "warn" | "brand" | "neutral" };

/** 행사별 상태: 누락 > 지연 > 미발송 > 완료. 발송 예정 전인 행사는 '예정 전'. */
export function rowState(e: ThankYouSendSummary["events"][number]): RowState {
  if (e.past_sent_on) return { label: `과거 발송 +${e.past_lag_days}일`, tone: "neutral" };
  if (!e.due) return { label: "예정 전", tone: "neutral" };
  if (e.missing > 0) return { label: "누락", tone: "danger" };
  if (e.delayed > 0) return { label: "지연", tone: "warn" };
  if (e.unsent > 0) return { label: "미발송", tone: "warn" };
  return { label: "완료", tone: "brand" };
}
