import { request } from './client';
import type {
  Answer, Article, Attendee, EventInfo, InterestProfile, InterestRecord, PendingProfile, Role, Unmet,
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
};
