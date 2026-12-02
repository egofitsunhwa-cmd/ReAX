// C 파트(한지원) 영업 인계 API 응답 타입. 필드는 docs/api/c-sales-lead-api.md 와 맞춘다.

export type HandoffStatus =
  | "인계 대기"
  | "연락 완료"
  | "견적 요청"
  | "미팅 확정"
  | "보류"
  | "종료"
  | "영업팀 요청";

/** 인계 목록 한 줄 (GET /api/sales/handoffs) */
export interface Handoff {
  id: number;
  participant_id: string;
  event_id: string;
  lead_types: string[];
  priority: string; // "1순위" ~ "5순위"
  due_date: string | null;
  status: HandoffStatus;
  overdue: boolean;
  name: string | null;
  company: string | null;
  job_title: string | null;
  event_name: string | null;
  question: string | null;
  interest: string | null;
  basis: string[] | null;
  rules_version: string;
  status_changed_at: string | null;
  status_note?: string | null;
}

/** 영업 후보·인계 누락 한 줄 (GET /api/sales/candidates, /api/sales/missing) */
export interface Lead {
  participant_id: string;
  event_id: string;
  event_name: string;
  event_date?: string;
  name: string;
  company: string;
  job_title?: string | null;
  lead_types: string[];
  priority: string;
  rank?: number;
  basis: string[];
}

export interface FollowUp extends Handoff {
  follow_up_date: string;
}

export interface StatusChange {
  from: HandoffStatus;
  to: HandoffStatus;
  note: string | null;
  follow_up_date: string | null;
  changed_by: string;
  changed_role: string;
  changed_at: string;
}

/** GET /api/reports/inquiries */
export interface InquiryReport {
  total: number;
  companies: number;
  by_event: {
    event_id: string | null;
    event_name: string;
    event_date: string | null;
    inquiries: number;
    companies: number;
  }[];
  items: {
    inquiry_type: string;
    inquiry_date: string;
    event_id: string | null;
    participant_id?: string;
    name?: string | null;
    company?: string;
  }[];
}

export const IN_PROGRESS: HandoffStatus[] = ["연락 완료", "견적 요청", "미팅 확정", "보류", "영업팀 요청"];

export function rankOf(priority: string): number {
  const n = Number.parseInt(priority, 10);
  return Number.isFinite(n) ? n : 9;
}
