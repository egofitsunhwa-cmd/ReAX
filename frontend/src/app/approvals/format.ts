import type { QueueItem } from "./types";

/** 기한 표시: 지연이면 그 이름(승인 지연·발송 지연), 아니면 D-n / 오늘. 예정 시각이 없으면 null. */
export function dueLabel(item: QueueItem, asOf: string): { text: string; late: boolean } | null {
  if (item.delay) return { text: item.delay, late: true };
  if (!item.scheduled_send_at) return null;
  const day = (s: string) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));
  const left = Math.round((day(item.scheduled_send_at) - day(asOf)) / 86_400_000);
  if (left < 0) return { text: "기한 지남", late: true };
  return { text: left === 0 ? "오늘" : `D-${left}`, late: false };
}

export function recipientLine(item: QueueItem): string {
  const r = item.recipient;
  const who = [r.name, r.job_title].filter(Boolean).join(" ");
  return [who, r.company].filter(Boolean).join(" · ") || r.email;
}

export function shortTime(iso: string): string {
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getMonth() + 1)}.${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** 승인 방식 칩: 감사 메일 묶음 = 공통, 그 밖의 묶음 = 일괄, 한 통씩 = 개별 */
export function methodLabel(item: QueueItem): "공통" | "일괄" | "개별" {
  if (item.individual) return "개별";
  return item.kind === "thank_you" ? "공통" : "일괄";
}

export const ACTION_LABEL: Record<string, string> = {
  request: "승인 요청",
  approve: "승인",
  reject: "반려",
  cancel: "승인 취소",
};
