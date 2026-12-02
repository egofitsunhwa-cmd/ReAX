// 발송 일정 API 응답 모양 (docs/api/approval-api.md '발송 일정 API'). 백엔드: backend/app/workflows/sending.py

export type SendState = "답변 필요" | "초안" | "승인 대기" | "반려" | "발송 대기" | "가상 발송 완료" | "보류" | "제외";

export interface CalendarGroup {
  kind: string;
  kind_label: string;
  event_id: string | null;
  issue_date: string | null;
  title: string;
  time: string;
  count: number;
  states: Partial<Record<SendState, number>>;
  chips: Record<string, number>;
}

export interface CalendarDay {
  date: string;
  weekday: string;
  is_today: boolean;
  business_day: boolean;
  groups: CalendarGroup[];
}

export interface Calendar {
  as_of: string;
  start: string;
  days: CalendarDay[];
  totals: Record<SendState, number>;
  simulation: { due_approved: number; due_blocked: number; sent_total: number; send_logs: number; real_sent: number };
}

export interface SendItem {
  draft_id: number;
  kind: string;
  kind_label: string;
  event_id: string | null;
  title: string;
  issue_date: string | null;
  subject: string;
  recipient: { name: string | null; company: string | null; email: string };
  scheduled_send_at: string | null;
  deadline_at: string | null;
  state: SendState;
  chips: string[];
  approved_by: string | null;
  sent_at: string | null;
}

export interface AlertItem {
  draft_id: number;
  kind_label: string;
  title: string;
  subject: string;
  stage: "d1" | "overdue";
  stage_label: string;
  deadline_at: string;
  outcome: "승인됨" | "반려됨" | "아직 대기" | "보냄";
}

export interface AlertMail {
  id: number;
  alert_date: string;
  sent_at: string;
  recipients: string[];
  subject: string;
  body: string;
  count: number;
  items: AlertItem[];
}

export interface Alerts {
  mails: AlertMail[];
  still_waiting: number;
}

export interface SimulateResult {
  virtual: boolean;
  sent: number;
  not_due: number;
  not_approved: number;
  blocked: { draft_id: number; subject: string; reason: string }[];
}
