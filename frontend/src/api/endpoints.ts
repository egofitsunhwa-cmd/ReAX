import { request } from './client';
import type {
  Answer, Article, Attendee, AutoSend, Draft, DraftKind, DraftPreview, EventInfo, InterestProfile, InterestRecord,
  MaterialsApprovalResult, PendingProfile, Role, ThankYouMonitor, Unmet,
} from './types';

// H-06 관심사·콘텐츠 화면이 쓰는 API (docs/api/b-part-api.md)
export const api = {
  // 관심사 (FR-036~043, 051)
  interests: (role: Role) => request<InterestRecord[]>(role, '/api/interests'),
  runInterests: (role: Role, eventId: string) =>
    request<Record<string, number>>(role, '/api/interests/run', { method: 'POST', params: { event_id: eventId } }),
  editInterest: (role: Role, participantId: string, eventId: string, topic: string, note?: string) =>
    request<InterestRecord>(role, `/api/interests/${participantId}/${eventId}`, {
      method: 'PATCH',
      body: { primary_topic: topic, note: note || undefined },
    }),
  unmet: (role: Role) => request<Unmet>(role, '/api/interests/unmet'),

  // 참가자 누적 프로필(판단 근거)
  profile: (role: Role, participantId: string) => request<InterestProfile>(role, `/api/interest-profiles/${participantId}`),
  runProfiles: (role: Role, eventId: string) =>
    request<Record<string, number>>(role, '/api/interest-profiles/run', { method: 'POST', params: { event_id: eventId } }),
  pendingProfiles: (role: Role) => request<PendingProfile[]>(role, '/api/interest-profiles/pending'),

  // 발행 글 (FR-044~050)
  articles: (role: Role) => request<Article[]>(role, '/api/content/articles', { params: { include_needs_check: true } }),

  // 답변 모음 (FR-195~197)
  answers: (role: Role) => request<Answer[]>(role, '/api/answers'),
  createAnswer: (
    role: Role,
    body: { question: string; answer_text: string; topic?: string | null; article_id?: string | null; event_id?: string },
  ) => request<Answer>(role, '/api/answers', { method: 'POST', body }),
  approveAnswer: (role: Role, id: number) =>
    request<{ refreshed_drafts: number; resolved_interests: number }>(role, `/api/answers/${id}/approve`, { method: 'POST' }),

  // 행사 · 참석자 (A 파트 API)
  event: (role: Role, eventId: string) => request<EventInfo>(role, `/api/events/${eventId}`),
  attendees: (role: Role, eventId: string) => request<Attendee[]>(role, `/api/events/${eventId}/attendees`),

  // 메일 초안 (FR-057~063, 096~098) — docs/api/b-part-api.md
  interest: (role: Role, participantId: string, eventId: string) =>
    request<InterestRecord>(role, `/api/interests/${participantId}/${eventId}`),
  drafts: (role: Role, params: { kind: DraftKind; event_id?: string; issue_date?: string }) =>
    request<Draft[]>(role, '/api/drafts', { params }),
  generateDrafts: (role: Role, body: { kind: DraftKind; event_id?: string; issue_date?: string }) =>
    request<Record<string, number>>(role, '/api/drafts/generate', { method: 'POST', body }),
  editDraft: (role: Role, id: number, body: { subject?: string; body?: string }) =>
    request<Draft>(role, `/api/drafts/${id}`, { method: 'PATCH', body }),
  regenerateDraft: (role: Role, id: number) => request<Draft>(role, `/api/drafts/${id}/regenerate`, { method: 'POST' }),
  previewDraft: (role: Role, id: number) => request<DraftPreview>(role, `/api/drafts/${id}/preview`),
  approveDraft: (role: Role, id: number) => request<Draft>(role, `/api/drafts/${id}/approve`, { method: 'POST' }),

  // 감사 메일 운영 (발표 자료 강사 승인, 문안 승인, 가상 발송, 누락·지연 탐지)
  thankYouMonitor: (role: Role) => request<ThankYouMonitor[]>(role, '/api/thank-you/monitor'),
  setMaterialsApproval: (role: Role, eventId: string, approved: boolean, note?: string) =>
    request<MaterialsApprovalResult>(role, `/api/thank-you/${eventId}/materials-approval`, { method: 'PUT', body: { approved, note } }),
  /** draftIds 를 주면 선택한 초안만, 없으면 행사 전체 */
  approveThankYou: (role: Role, eventId: string, draftIds?: number[]) =>
    request<{ approved?: number; needs_individual?: number; not_ready?: number; ignored?: number }>(
      role, `/api/thank-you/${eventId}/approve`, { method: 'POST', body: draftIds ? { draft_ids: draftIds } : undefined }),
  virtualSend: (role: Role, eventId: string, draftIds?: number[]) =>
    request<{ sent?: number; not_approved?: number; not_due?: number; blocked?: number; recheck_failed?: number; already_sent?: number }>(
      role, `/api/thank-you/${eventId}/virtual-send`, { method: 'POST', body: draftIds ? { draft_ids: draftIds } : undefined }),
  // 예약 자동 발송 (승인된 초안만, 예정 시각이 지난 것만)
  setAutoSend: (role: Role, eventId: string, enabled: boolean) =>
    request<AutoSend>(role, `/api/thank-you/${eventId}/auto-send`, { method: 'PUT', body: { enabled } }),
  runAutoSend: (role: Role) => request<Record<string, number | string>[]>(role, '/api/thank-you/auto-send/run', { method: 'POST' }),
};
