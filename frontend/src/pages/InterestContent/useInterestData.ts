import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../api/endpoints';
import { ApiError } from '../../api/client';
import type { Answer, Article, EventInfo, InterestRecord, PendingProfile, Role, Unmet } from '../../api/types';

export interface PageData {
  records: InterestRecord[];
  events: EventInfo[];
  articles: Article[];
  unmet: Unmet | null;
  pending: PendingProfile[];
  answers: Answer[];
}

const EMPTY: PageData = { records: [], events: [], articles: [], unmet: null, pending: [], answers: [] };

export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 403) return '이 권한으로는 볼 수 없는 정보입니다. 본부장 또는 운영 매니저 권한으로 전환해 주세요.';
    return e.message;
  }
  return '서버에 연결하지 못했습니다. 백엔드가 실행 중인지 확인해 주세요.';
}

/** 화면에 필요한 데이터를 한 번에 읽는다. 권한이 바뀌면 다시 읽는다. */
export function useInterestData(role: Role) {
  const [data, setData] = useState<PageData>(EMPTY);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [error, setError] = useState('');
  const attendees = useRef(new Map<string, Set<string>>());
  const [attendeeVersion, setAttendeeVersion] = useState(0);

  const load = useCallback(async () => {
    setStatus((s) => (s === 'ready' ? s : 'loading'));
    try {
      const records = await api.interests(role);
      const ids = [...new Set(records.map((r) => r.event_id))].sort();
      const [events, articles, unmet, pending, answers] = await Promise.all([
        Promise.all(ids.map((id) => api.event(role, id))),
        api.articles(role),
        api.unmet(role),
        api.pendingProfiles(role),
        api.answers(role),
      ]);
      setData({ records, events, articles, unmet, pending, answers });
      setStatus('ready');
      setError('');
    } catch (e) {
      if (!(e instanceof ApiError)) console.error('관심사 화면 데이터를 불러오지 못했습니다', e); // 권한·서버 오류는 화면에 안내하므로 로그에 남기지 않는다
      setData(EMPTY);
      setStatus('error');
      setError(errorText(e));
    }
  }, [role]);

  useEffect(() => { void load(); }, [load]);

  /** 행사의 실제 참석자 목록 (참석자 수·표 집계의 기준). 한 번 읽으면 캐시한다. */
  const ensureAttendees = useCallback(async (eventId: string) => {
    if (!eventId || attendees.current.has(eventId)) return;
    try {
      const list = await api.attendees(role, eventId);
      attendees.current.set(eventId, new Set(list.map((a) => a.participant_id)));
      setAttendeeVersion((v) => v + 1);
    } catch { /* 참석자 목록을 못 읽으면 신청자 전체로 보여 준다 */ }
  }, [role]);

  return { data, status, error, reload: load, ensureAttendees, attendees: attendees.current, attendeeVersion };
}
