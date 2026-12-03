// 상단바 검색·알림 API 응답 형식
import type { DraftKind } from "./types";

export interface SearchResult {
  query: string;
  too_short: boolean;
  participants: {
    total: number;
    items: { participant_id: string; name: string; company: string; job_title: string | null; email: string; events: number; attended: number; last_event: string }[];
  };
  events: { total: number; items: { event_id: string; name: string; event_date: string; event_type: string }[] };
  mails: {
    total: number;
    items: { draft_id: number; kind: DraftKind; kind_label: string; event_id: string | null; issue_date: string | null; subject: string; recipient: string; status: string; approved: boolean; sent: boolean }[];
  };
}

export interface Notifications {
  role: string;
  count: number;
  items: { key: string; label: string; count: number; href: string; urgent: boolean }[];
}

/** 검색 결과의 메일을 누르면 그 초안이 선택된 메일 초안 화면으로 갑니다. */
export function draftHref(m: SearchResult["mails"]["items"][number]): string {
  const q = new URLSearchParams({ tab: m.kind, draft: String(m.draft_id) });
  if (m.event_id) q.set("event", m.event_id);
  if (m.issue_date) q.set("issue", m.issue_date);
  return `/drafts?${q.toString()}`;
}
