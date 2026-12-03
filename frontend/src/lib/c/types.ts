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
  /** 기한을 며칠 넘겼는지 (인계 대기일 때만, 아니면 0) */
  overdue_days?: number;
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
  /** 최근 7일 안에 연락 결과가 입력됨 — 매니저 '영업 결과 도착' 알림 (12-03 마무리) */
  result_new?: boolean;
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

/** FR-138·212 전달 묶음 (B의 build_packet). 키는 백엔드 그대로 */
export interface Packet {
  참가자?: { 이름?: string; 회사?: string; 직함?: string | null; 이메일?: string; "마케팅 수신 동의"?: boolean | null };
  행사?: { event_id?: string; 행사명?: string; 개최일?: string; "이전 참석"?: string[] };
  질문?: string | null;
  답변?: { 작성?: string; 승인?: string | null; "현장 답변"?: string | null; 내용?: string } | null;
  설문?: { "듣고 싶은 주제"?: string | null; "도움이 된 내용"?: string | null; "도입 검토"?: string | null; "연락 희망"?: boolean | null } | null;
  관심사?: { 대표?: string; 근거?: string[] } | null;
  "과거 연락"?: { source?: string; contacted_at?: string; method?: string; memo?: string; result?: string | null }[];
  "인계 근거"?: string[];
}

/** GET /api/sales/handoffs/{id}/results — 매니저·본부장에게는 메모·약속·방법이 빠져 온다 (FR-144) */
export interface SalesResultRow {
  id: number;
  outcome: string;
  status_after: string;
  contacted_at: string;
  recorded_by: string;
  recorded_at: string;
  method?: string;
  memo?: string | null;
  promise_text?: string | null;
  promise_owner?: string | null;
  promise_due?: string | null;
}

export interface HandoffDetail {
  handoff: Handoff & { packet: Packet };
  results: SalesResultRow[];
  history: StatusChange[];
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

/** FR-140·141 영업 연락 결과 → 바뀌는 상태 (백엔드 sales/service.py OUTCOME_TO_STATUS 와 같게) */
export const OUTCOME_TO_STATUS = {
  "연락 완료": "연락 완료",
  "회신 없음": "연락 완료",
  "소개서 발송": "연락 완료",
  "견적 요청": "견적 요청",
  "미팅 확정": "미팅 확정",
  "다음 분기 재연락": "보류",
  "진행 안 함": "종료",
} as const satisfies Record<string, HandoffStatus>;
export type Outcome = keyof typeof OUTCOME_TO_STATUS;
export const OUTCOMES = Object.keys(OUTCOME_TO_STATUS) as Outcome[];
export const CONTACT_METHODS = ["전화", "메일", "방문", "화상 미팅"] as const;

/** 영업팀장 결과 입력 (POST /api/sales/handoffs/{id}/results) */
export interface ResultInput {
  outcome: Outcome;
  contacted_at: string;
  method: string;
  memo: string;
  /** 보류(다음 분기 재연락)일 때만 */
  follow_up_date?: string;
}

export function rankOf(priority: string): number {
  const n = Number.parseInt(priority, 10);
  return Number.isFinite(n) ? n : 9;
}
