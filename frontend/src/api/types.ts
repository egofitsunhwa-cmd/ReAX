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
