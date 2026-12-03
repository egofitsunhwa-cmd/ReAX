// 백엔드(B 파트) 응답 타입. 필드는 docs/api/b-part-api.md 와 맞춘다.
export type Role = 'head' | 'ops' | 'sales';

export type TagSource = 'known_question' | 'pre_question' | 'survey_q5' | 'job_title' | 'event_type';
export type AnswerStatus = '글로 안내 가능' | '담당자 답변 필요' | '질문 없음';

export interface Tag {
  topic: string;
  source: TagSource;
  evidence: string;
  confidence: number;
  inferred: boolean;
}

export interface Recommendation {
  article_id: string | null;
  title: string | null;
  url: string | null;
  topic: string | null;
  reason: string;
  score: number;
  answer_status: AnswerStatus;
}

export interface InterestRecord {
  participant_id: string;
  event_id: string;
  primary_topic: string;
  tags: Tag[];
  adoption: { level: 'strong' | 'planning' | 'none'; evidence: string[]; reasons: string[] };
  recommendation: Recommendation;
  engine: 'rules' | 'rules+llm' | 'cache';
  needs_review: boolean;
  review_reasons: string[];
  new_topic_suggestion: string | null;
  edited_by: string | null;
}

export interface EventInfo {
  event_id: string;
  name: string;
  event_type: string;
  event_date: string;
  applications: number;
  attended: number;
  absent: number;
  unknown: number;
}

export interface Attendee {
  participant_id: string;
  name?: string; // 내부 화면에서만 사용. 이메일은 받아도 화면에 저장·표시하지 않는다
}

export interface Article {
  article_id: string;
  published_at: string;
  channel: string;
  title: string;
  topic: string;
  audience: string;
  url: string;
  status: 'active' | 'needs_check';
  status_reason: string | null;
}

export interface UnmetQuestion {
  question: string;
  topic: string;
  participants: number;
  events: string[];
  related_article: { article_id: string | null; title: string } | null;
  reason: string | null;
}

export interface Unmet {
  '답하는 글이 없는 질문': UnmetQuestion[];
  '주제별 미충족 질문 수': [string, number][];
  '추천 글 없는 관심사': [string, number][];
  '발행 글이 없는 주제': string[];
  '새 주제 제안': [string, number][];
}

export interface Answer {
  id: number;
  question: string;
  answer_text: string;
  topic: string | null;
  article_id: string | null;
  field_answer_by: string | null;
  event_id: string | null;
  author: string;
  author_role: string;
  status: 'draft' | 'approved';
  approved_by: string | null;
}

export interface Evidence {
  record_id: string;
  kind: 'question' | 'survey';
  event_id: string;
  quote: string;
  record_date: string;
  date_basis: string;
}

export interface ProfileInterest {
  interest_id: string;
  topic: string;
  role: 'primary' | 'secondary';
  evidence_type: 'explicit' | 'inferred' | 'unconfirmed';
  specific_interest: string | null;
  purpose: string | null;
  evidence: Evidence[];
  question_record_count: number;
  distinct_question_events: number;
  survey_count: number;
  repeated_records: boolean;
  span_days: number | null;
  inferred_basis: string[];
  manually_set: boolean;
  edited_by: string | null;
  edit_note: string | null;
  requires_review: boolean;
  review_reasons: string[];
}

export interface InterestProfile {
  participant_id: string;
  interests: ProfileInterest[];
  engagement: { registrations: number; attended: number };
  adoption_intent: { status: string | null; source_event_id: string | null };
  contact_requested: { requested: boolean | null };
  needs_answer_events: string[];
  requires_review: boolean;
  review_reasons: string[];
}

export interface PendingProfile {
  participant_id: string;
  reason: 'no_profile' | 'stale' | 'llm_failed';
}

// ---- 메일 초안 (O-07) ----------------------------------------------------------------------------------
export type DraftKind = 'thank_you' | 'custom' | 'answer' | 'regular' | 'newsletter';
/** 행사 단위(맞춤 연락·답변 메일) / 회차 단위(정기 콘텐츠·뉴스레터) 운영 대상 */
export type BatchKind = 'custom' | 'answer' | 'regular' | 'newsletter';
export type DraftStatus = 'ready' | 'needs_answer' | 'blocked' | 'excluded';

export interface PolicyViolation {
  rule: string;
  severity: 'error' | 'warn';
  message: string;
}

export interface PolicyReport {
  passed: boolean;
  errors: number;
  warnings: number;
  violations: PolicyViolation[];
}

export interface Draft {
  id: number;
  kind: DraftKind;
  participant_id: string | null;
  event_id: string | null;
  issue_date: string | null;
  subject: string;
  body: string; // {{호칭}}·{{발신자}} 토큰 상태 (이름·이메일은 미리보기에서만 결합)
  status: DraftStatus;
  reasons: string[];
  article_ids: string[];
  personalization: string[];
  policy: PolicyReport | null;
  version: number;
  edited_by: string | null;
  scheduled_send_at: string | null;
  deadline_at?: string | null;
  sent_at: string | null;
  approved_by: string | null;
  approved_at: string | null;
  delay_reason: '승인 지연' | '발송 지연' | null;
  overdue: boolean;
  overdue_days: number;
  /** 영업팀에 넘어가 보류된 맞춤 연락·답변 메일 (메일 정책 §3.2·§7) */
  sales_hold?: boolean;
}

export interface DraftPreview {
  draft_id: number;
  kind: DraftKind;
  status: DraftStatus;
  reasons: string[];
  version: number;
  from: string;
  to: string;
  subject: string;
  body: string;
  links: string[];
  articles: { article_id: string; title: string; url: string; published_at: string }[];
  personalization: string[];
  policy: PolicyReport | null;
}

export interface ThankYouMonitor {
  event_id: string;
  name: string;
  event_date: string;
  ended: boolean;
  state: string;
  scheduled_send_at: string;
  approval_alert_at: string;
  approval_alert_due: boolean;
  attendees: number;
  drafts: number;
  by_status: Record<string, number>;
  sent: number;
  unsent: number;
  unapproved: number;
  overdue: number;
  overdue_days?: number;
  delay: Record<string, number>;
  missing: number;
  missing_participants: string[];
  materials_approved: boolean;
  issues: string[];
  auto_send: AutoSend;
}

export interface AutoSend {
  event_id: string;
  enabled: boolean;
  updated_by: string | null;
  last_run_at: string | null;
  last_result: Record<string, number> | null;
}

export interface MaterialsApprovalResult {
  event_id: string;
  approved: boolean;
  drafts: Record<string, number>;
}

/** GET /api/drafts/batch/status — 맞춤 연락·답변 메일(행사)·정기 콘텐츠·뉴스레터(회차)의 승인·발송 현황 */
export interface BatchStatus {
  kind: BatchKind;
  event_id: string | null;
  issue_date: string | null;
  drafts: number;
  by_status: Record<string, number>;
  sent: number;
  unsent: number;
  unapproved: number;
  delay: Record<string, number>;
  expired: number;
  scheduled_send_at: string;
  deadline_at: string | null;
  approval_alert_at: string;
  approval_alert_due: boolean;
  issues: string[];
}

/** GET /api/participants/{id}/contact-history (FR-075) */
export interface ContactHistory {
  participant_id: string;
  email_registered: boolean;
  mails: {
    draft_id: number;
    kind: DraftKind;
    event_id: string | null;
    issue_date: string | null;
    subject: string;
    status: DraftStatus;
    scheduled_send_at: string | null;
    sent_at: string | null;
  }[];
  questions: { event_id: string; question: string; answer: string | null; answered_in_field_by: string | null }[];
  past_contacts: { source: string; event_id: string; contacted_at: string; method: string; memo: string | null }[];
  /** FR-085 전달한(또는 전달 예정인) 글 */
  deliveries?: {
    article_id: string;
    title: string | null;
    kind: DraftKind;
    event_id: string | null;
    issue_date: string | null;
    sent: boolean;
    sent_at: string | null;
  }[];
  individual_contacts_sent: number;
  repeat_blocked: boolean;
  repeat_reason: string | null;
  reply_tracking: boolean;
}

export interface BatchResult {
  approved?: number;
  needs_individual?: number;
  not_ready?: number;
  expired?: number;
  sent?: number;
  not_approved?: number;
  not_due?: number;
  blocked?: number;
  recheck_failed?: number;
  held?: number;
}

/** GET /api/thank-you/summary — 대시보드: 행사별 감사 메일 건수와 발송률 */
export interface SendCounts {
  target: number;
  sent: number;
  unsent: number;
  delayed: number;
  missing: number;
}
export interface ThankYouSendSummary {
  as_of: string;
  events: (SendCounts & {
    event_id: string;
    name: string;
    event_date: string;
    due: boolean;
    scheduled_send_at: string;
    excluded: number;
    /** 이 시스템 전에 감사 메일을 보낸 기록(원본 행사 목록) */
    past_sent_on?: string | null;
    past_lag_days?: number | null;
  })[];
  /** 발송 예정이 지난 행사의 합계. 대상이 없으면 비율은 null */
  total: SendCounts & { past_sent?: number; sent_rate: number | null; unsent_rate: number | null };
}

/** GET /api/ai/status — 관심사 분석에서 AI(LLM)를 쓰는지 */
export interface AiStatus {
  enabled: boolean;
  provider: string | null;
  model: string | null;
  ai_records: number;
  /** AI 없이 분석돼, AI 가 켜지면 다시 분석할 결과 수 */
  rules_only_waiting: number;
  /** DB 에 저장돼 다시 쓰는 AI 답 수 (키가 없어도 사용) */
  saved_answers: number;
}
