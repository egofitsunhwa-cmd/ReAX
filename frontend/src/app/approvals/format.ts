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
  send: "가상 발송",
  send_blocked: "발송 막힘",
  exclude: "발송 제외",
};

/** 기한 아래 한 줄: "07.10 09:00 예정 · 3일 지남" / "07.10 09:00 예정". 예정 시각이 없으면 null. */
export function dueDetail(item: QueueItem, asOf: string): string | null {
  if (!item.scheduled_send_at) return null;
  const when = `${shortTime(item.scheduled_send_at)} 예정`;
  const day = (x: string) => Date.UTC(+x.slice(0, 4), +x.slice(5, 7) - 1, +x.slice(8, 10));
  const late = Math.round((day(asOf) - day(item.scheduled_send_at)) / 86_400_000);
  return late >= 1 ? `${when} · ${late}일 지남` : when;
}

/** "5분 전" · "3시간 전" · "2일 전" (기준 시각 asOf) */
export function ago(iso: string, asOf: string): string {
  const min = Math.max(0, Math.floor((Date.parse(asOf) - Date.parse(iso)) / 60_000));
  if (min < 60) return `${min}분 전`;
  if (min < 60 * 24) return `${Math.floor(min / 60)}시간 전`;
  return `${Math.floor(min / 60 / 24)}일 전`;
}

/** 승인 이력 묶기: 같은 사람이 같은 분에 같은 메일(제목·종류)로 같은 일을 하면 한 줄로 (묶음 승인 6통 → 1줄). */
export function groupLogs<T extends { action: string; actor: string; kind_label: string; subject: string; note: string | null; created_at: string }>(
  logs: T[],
): { first: T; items: T[] }[] {
  const out: { key: string; first: T; items: T[] }[] = [];
  for (const l of logs) {
    const key = [l.action, l.actor, l.kind_label, l.subject, l.note ?? "", l.created_at.slice(0, 16)].join("|");
    const last = out[out.length - 1];
    if (last && last.key === key) last.items.push(l);
    else out.push({ key, first: l, items: [l] });
  }
  return out.map(({ first, items }) => ({ first, items }));
}
