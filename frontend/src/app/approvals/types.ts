// 승인 흐름 API 응답 모양 (docs/api/approval-api.md). 백엔드: backend/app/workflows/

export type MailKind = "thank_you" | "custom" | "answer" | "regular" | "newsletter";
export type Role = "head" | "ops" | "sales";

export interface QueueItem {
  draft_id: number;
  kind: MailKind;
  kind_label: string;
  event_id: string | null;
  event_name: string | null;
  issue_date: string | null;
  recipient: { name: string | null; company: string | null; job_title: string | null; email: string };
  subject: string;
  stage: "pending" | "approved" | "rejected";
  stage_label: string;
  individual: boolean;
  individual_reasons: string[];
  /** 영업팀에 넘어간 고객의 맞춤·답변 메일: 본부장만 한 통씩 '영업 중이지만 보내기' */
  sales_hold: boolean;
  requested_by: string;
  requested_at: string;
  scheduled_send_at: string | null;
  delay: string | null;
  policy_warnings: number;
  /** FR-205 이렇게 맞춰 쓴 이유 (질문·관심 분야·지난 기록) */
  personalization: string[];
}

export interface RejectedItem extends QueueItem {
  reason: string | null;
  rejected_by: string | null;
  rejected_at: string | null;
  fixed: boolean;
}

export interface UnsendableItem extends QueueItem {
  blocked_reason: string;
}

export interface QueueGroup {
  event_id: string | null;
  event_name: string | null;
  kind: MailKind;
  kind_label: string;
  count: number;
  batch: number;
  individual: number;
}

export interface Queue {
  as_of: string;
  summary: {
    total: number;
    individual: number;
    delayed: number;
    by_kind: Record<string, number>;
    needs_re_request: number;
    /** 승인된 초안 수(어느 화면에서 승인했든)와 그중 오늘 승인한 수. 옛 서버에는 없다. */
    approved?: number;
    approved_today?: number;
    /** 승인해도 보낼 수 없어 따로 묶은 메일 수. 옛 서버에는 없다 */
    unsendable?: number;
  };
  groups: QueueGroup[];
  items: QueueItem[];
  rejected: RejectedItem[];
  /** 보낼 수 없음: 이미 감사 메일을 보낸 행사 · 행사 후 7일이 지난 맞춤·답변. 승인 대기 숫자에 넣지 않는다. 옛 서버에는 없다 */
  unsendable?: UnsendableItem[];
  needs_re_request_draft_ids: number[];
}

export interface KindPermission {
  batch: boolean;
  individual: boolean;
  delegated: boolean;
  reason: string | null;
}

/** 승인을 맡길 수 있는 운영 매니저 (GET /api/approvals/delegates) */
export interface Delegate {
  login_id: string;
  name: string;
}

export interface Delegation {
  id: number;
  delegate: string | null;
  /** 맡긴 사람의 계정 이름. 옛 서버에는 없다 */
  delegate_name?: string | null;
  kinds: MailKind[];
  kind_labels: string[];
  include_individual: boolean;
  start_date: string;
  end_date: string;
  active: boolean;
  created_by: string;
  canceled_by?: string | null;
  canceled_at?: string | null;
}

export interface Permissions {
  role: Role;
  actor: string;
  kinds: Record<MailKind, KindPermission>;
  active_delegations: Delegation[];
}

export interface ApprovalLog {
  id: number;
  draft_id: number;
  kind_label: string;
  event_name: string | null;
  subject: string;
  action: "request" | "approve" | "reject" | "cancel" | "send" | "send_blocked" | "exclude";
  to_label: string;
  actor: string;
  /** 화면에 보일 이름 (계정 이름, 없으면 역할 이름). 옛 서버에는 없다 */
  actor_name?: string;
  actor_role: string;
  note: string | null;
  created_at: string;
}

export interface GroupPreview {
  event_id: string | null;
  kind: MailKind;
  kind_label: string;
  will_approve: number;
  draft_ids: number[];
  left_out: { draft_id: number; reason: string }[];
  can_approve: boolean;
  cannot_reason: string | null;
  label: string;
}

export interface MailPreview {
  draft_id: number;
  from: string;
  to: string;
  subject: string;
  body: string;
  links: string[];
}

/** FR-106 발송 제외 목록 (수신 동의 브랜치 GET /api/consent/exclusions) */
export interface Exclusions {
  event_id: string | null;
  issue_date: string | null;
  kind: MailKind;
  kind_label: string;
  total: number;
  by_reason: Record<string, number>;
  people: {
    participant_id: string;
    name: string | null;
    company: string | null;
    job_title: string | null;
    reason: string;
    note: string | null;
    rerouted_to: MailKind | null;
  }[];
}

export interface Problem {
  draft_id: number;
  reason: string;
}
