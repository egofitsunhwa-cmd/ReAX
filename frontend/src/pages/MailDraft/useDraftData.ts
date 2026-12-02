import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../api/endpoints';
import { ApiError } from '../../api/client';
import type { Draft, EventInfo, InterestRecord, Role, ThankYouMonitor } from '../../api/types';
import type { Names } from '../../lib/drafts';
import { errorText } from '../InterestContent/useInterestData';

export interface DraftData {
  monitor: ThankYouMonitor[];
  event: EventInfo | null;
  people: InterestRecord[]; // 선택한 행사의 신청자 (관심사 분석 대상)
  attended: Set<string> | undefined;
  thankYou: Draft[];
  custom: Draft[];
  regular: Draft[]; // 모든 회차
  names: Names; // 참가자 아이디 → 이름 (참석한 적 있는 사람)
}

const EMPTY: DraftData = { monitor: [], event: null, people: [], attended: undefined, thankYou: [], custom: [], regular: [], names: new Map() };

/** 메일 초안 화면 데이터. 행사를 바꾸면 그 행사의 초안·신청자·참석자를 다시 읽는다. */
export function useDraftData(role: Role, eventId: string) {
  const [data, setData] = useState<DraftData>(EMPTY);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [error, setError] = useState('');
  const records = useRef<InterestRecord[] | null>(null);
  const names = useRef<Names | null>(null);
  const [firstEvent, setFirstEvent] = useState('');

  const load = useCallback(async () => {
    try {
      const monitor = await api.thankYouMonitor(role);
      const ev = eventId || monitor[0]?.event_id || '';
      setFirstEvent(monitor[0]?.event_id ?? '');
      if (!records.current) records.current = await api.interests(role);
      if (!names.current) {
        // 목록·받는 사람에 이름을 보여 주려고 모든 행사의 참석자 이름을 한 번만 읽는다 (이메일은 쓰지 않는다)
        const all = await Promise.all(monitor.map((m) => api.attendees(role, m.event_id).catch(() => [])));
        names.current = new Map(all.flat().filter((a) => a.name).map((a) => [a.participant_id, a.name as string]));
      }
      const [event, attendees, thankYou, custom, regular] = await Promise.all([
        ev ? api.event(role, ev) : Promise.resolve(null),
        ev ? api.attendees(role, ev) : Promise.resolve([]),
        ev ? api.drafts(role, { kind: 'thank_you', event_id: ev }) : Promise.resolve([]),
        ev ? api.drafts(role, { kind: 'custom', event_id: ev }) : Promise.resolve([]),
        api.drafts(role, { kind: 'regular' }),
      ]);
      setData({
        monitor, event, thankYou, custom, regular, names: names.current ?? new Map(),
        people: (records.current ?? []).filter((r) => r.event_id === ev),
        attended: new Set(attendees.map((a) => a.participant_id)),
      });
      setStatus('ready');
      setError('');
    } catch (e) {
      if (!(e instanceof ApiError)) console.error('메일 초안 데이터를 불러오지 못했습니다', e);
      setData(EMPTY);
      setStatus('error');
      setError(errorText(e));
    }
  }, [role, eventId]);

  useEffect(() => { records.current = null; names.current = null; }, [role]);
  useEffect(() => { void load(); }, [load]);

  return { data, status, error, reload: load, firstEvent };
}
