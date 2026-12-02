import { useEffect, useMemo, useState } from 'react';
import { api } from '../../api/endpoints';
import type { InterestRecord } from '../../api/types';
import { Layout, Sidebar, Topbar, type Route } from '../../components/Shell';
import { useRole } from '../../context/RoleContext';
import { UNCLASSIFIED, articleRows, questionGroups, summarizeTopics, type QuestionGroup } from '../../lib/aggregate';
import { AnswerDraftCard } from './AnswerDraftCard';
import { ContentMatching } from './ContentMatching';
import { EvidenceDrawer } from './EvidenceDrawer';
import { InterestTable } from './InterestTable';
import { UnmetCard } from './UnmetCard';
import { errorText, useInterestData } from './useInterestData';

type DrawerState = { title: string; records: InterestRecord[] } | null;

export function InterestContentPage({ onNavigate }: { onNavigate: (r: Route) => void }) {
  const { role, canEdit } = useRole();
  const { data, status, error, reload, ensureAttendees, attendees, attendeeVersion } = useInterestData(role);
  const [eventId, setEventId] = useState('');
  const [topic, setTopic] = useState<string | null>(null);
  const [drawer, setDrawer] = useState<DrawerState>(null);
  const [toast, setToast] = useState('');
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (!eventId && data.events.length) setEventId(data.events[0].event_id);
  }, [data.events, eventId]);
  useEffect(() => { void ensureAttendees(eventId); }, [eventId, ensureAttendees]);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(''), 5000);
    return () => clearTimeout(t);
  }, [toast]);

  const event = data.events.find((e) => e.event_id === eventId);
  // 참석자 기준으로 집계한다 (참석자 목록을 아직 못 읽었으면 신청자 전체)
  const records = useMemo(() => {
    const present = attendees.get(eventId);
    return data.records.filter((r) => r.event_id === eventId && (!present || present.has(r.participant_id)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.records, eventId, attendeeVersion]);

  const rows = useMemo(() => summarizeTopics(records), [records]);
  const current = topic && rows.some((r) => r.topic === topic) ? topic : rows[0]?.topic ?? null;
  const topicRecords = useMemo(() => records.filter((r) => r.primary_topic === current), [records, current]);
  const articles = useMemo(() => (current ? articleRows(current, records, data.articles) : []), [current, records, data.articles]);
  const groups = useMemo(() => questionGroups(topicRecords), [topicRecords]);
  const reviewRecords = useMemo(() => records.filter((r) => r.needs_review), [records]);
  const topicNames = useMemo(() => [...new Set([...rows.map((r) => r.topic), ...data.articles.map((a) => a.topic)])].filter((t) => t !== UNCLASSIFIED).sort(), [rows, data.articles]);

  async function rerun() {
    setRunning(true);
    try {
      const a = await api.runInterests(role, eventId);
      await api.runProfiles(role, eventId);
      await reload();
      setToast(`분석을 다시 실행했습니다 · 관심사 ${(a.updated ?? 0) + (a.created ?? 0)}건 갱신`);
    } catch (e) {
      setToast(errorText(e));
    } finally {
      setRunning(false);
    }
  }
  const changed = async (message: string) => { setDrawer(null); await reload(); setToast(message); };
  const openQuestion = (g: QuestionGroup) => setDrawer({ title: `근거 보기 · “${g.question}”`, records: g.records });

  return (
    <Layout
      sidebar={<Sidebar eventCount={data.events.length} route="interests" onNavigate={onNavigate} />}
      topbar={<Topbar route="interests" alertCount={reviewRecords.length} onAlerts={() => setDrawer({ title: '담당자 확인이 필요한 항목', records: reviewRecords })} />}
    >
      <div className="page-header">
        <div>
          <h1>관심사·콘텐츠</h1>
          <p>Q-01 관심사 추출 결과와 발행 글 매칭 · 발송일 이전에 발행된 글만 추천</p>
        </div>
        <div className="actions">
          <select className="select" aria-label="행사 선택" value={eventId} onChange={(e) => { setEventId(e.target.value); setTopic(null); }}>
            {data.events.map((e) => <option key={e.event_id} value={e.event_id}>{e.event_id} · {e.name}</option>)}
          </select>
          <button type="button" className="btn primary" onClick={() => void rerun()} disabled={!canEdit || running || !eventId}>
            {running ? '분석 중…' : '분석 다시 실행'}
          </button>
        </div>
      </div>

      {status === 'error' && <div className="notice err" role="alert" style={{ marginTop: 20 }}>{error}</div>}
      {status === 'loading' && <div className="empty">불러오는 중…</div>}
      {data.pending.length > 0 && (
        <div className="banner" role="status">분석이 필요한 참가자 {data.pending.length}명이 있습니다. “분석 다시 실행”으로 처리해 주세요.</div>
      )}

      {status === 'ready' && (
        <>
          <div className="row r1">
            <div>
              <h2 className="section">관심사 추출 결과 · 참석자 {event?.attended ?? records.length}명</h2>
              <InterestTable
                rows={rows}
                selected={current}
                onSelect={setTopic}
                onReview={(t) => setDrawer({ title: `담당자 확인이 필요한 항목 · ${t}`, records: records.filter((r) => r.primary_topic === t && r.needs_review) })}
              />
            </div>
            <div>
              <h2 className="section">콘텐츠 매칭 · {current ?? '관심사를 선택하세요'}</h2>
              <ContentMatching rows={articles} />
            </div>
          </div>
          <div className="row r2">
            <UnmetCard unmet={data.unmet} topic={current} />
            <AnswerDraftCard
              groups={groups}
              answers={data.answers}
              eventId={eventId}
              onEvidence={openQuestion}
              onApplied={(m) => { void reload(); setToast(m); }}
            />
          </div>
        </>
      )}

      {drawer && <EvidenceDrawer title={drawer.title} records={drawer.records} topics={topicNames} onClose={() => setDrawer(null)} onChanged={(m) => void changed(m)} />}
      {toast && <div className="toast" role="status">{toast}</div>}
    </Layout>
  );
}
