import { useEffect, useMemo, useState } from 'react';
import { api } from '../../api/endpoints';
import type { Draft, DraftKind, DraftPreview, InterestRecord } from '../../api/types';
import { Layout, Sidebar, Topbar, type Route } from '../../components/Shell';
import { useRole } from '../../context/RoleContext';
import { buildRows, summary } from '../../lib/drafts';
import { errorText } from '../InterestContent/useInterestData';
import { DraftEditor } from './DraftEditor';
import { DraftList, isAttention, type Filter } from './DraftList';
import { PreviewModal } from './PreviewModal';
import { JudgementCard, PolicyCheckCard } from './SidePanels';
import { ThankYouOps } from './ThankYouOps';
import { useDraftData } from './useDraftData';

const TABS: { kind: DraftKind; label: string }[] = [
  { kind: 'thank_you', label: '감사 메일' }, { kind: 'custom', label: '맞춤 연락' }, { kind: 'regular', label: '정기 콘텐츠' },
];

export function MailDraftPage({ onNavigate }: { onNavigate: (r: Route) => void }) {
  const { role, canEdit } = useRole();
  const [eventId, setEventId] = useState('');
  const [tab, setTab] = useState<DraftKind>('thank_you');
  const [issue, setIssue] = useState('');
  const [filter, setFilter] = useState<Filter>('all');
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [preview, setPreview] = useState<DraftPreview | null>(null);
  const [showPreview, setShowPreview] = useState(false);
  const [interest, setInterest] = useState<InterestRecord | null>(null);
  const [toast, setToast] = useState('');
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState<Set<number>>(new Set());
  const { data, status, error, reload, firstEvent } = useDraftData(role, eventId);

  useEffect(() => { if (!eventId && firstEvent) setEventId(firstEvent); }, [firstEvent, eventId]);
  useEffect(() => { setChecked(new Set()); }, [eventId, tab, role]);                    // 행사·탭·권한이 바뀌면 선택을 비운다
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(''), 6000);
    return () => clearTimeout(t);
  }, [toast]);

  const issues = useMemo(() => [...new Set(data.regular.map((d) => d.issue_date).filter((x): x is string => !!x))].sort().reverse(), [data.regular]);
  const currentIssue = issue && issues.includes(issue) ? issue : issues[0] ?? '';
  const drafts: Draft[] = tab === 'thank_you' ? data.thankYou : tab === 'custom' ? data.custom : data.regular.filter((d) => d.issue_date === currentIssue);
  const rows = useMemo(() => buildRows({ kind: tab, drafts, people: data.people, attended: data.attended }), [tab, drafts, data.people, data.attended]);
  const sum = summary(rows, tab === 'regular' ? rows.length : data.event?.applications ?? rows.length);
  const count = (list: Draft[]) => list.filter((d) => d.status !== 'excluded').length;
  const counts: Record<DraftKind, number> = {
    thank_you: count(data.thankYou), custom: count(data.custom), regular: count(data.regular.filter((d) => d.issue_date === currentIssue)),
  };

  const row = rows.find((r) => r.key === selectedKey) ?? rows[0] ?? null;
  const draft = row?.draft ?? null;
  const isHead = role === 'head';
  const attention = rows.filter((r) => isAttention(r.kind)).length;
  const monitor = data.monitor.find((m) => m.event_id === eventId);
  const approvedCount = data.thankYou.filter((d) => d.approved_at).length;

  // 선택한 초안의 미리보기(발신자·받는 사람)와, 맞춤·감사 메일의 관심사 판단 근거를 읽는다
  useEffect(() => {
    setPreview(null);
    if (!draft) return;
    let alive = true;
    api.previewDraft(role, draft.id).then((p) => alive && setPreview(p)).catch(() => undefined);
    return () => { alive = false; };
  }, [role, draft?.id, draft?.version]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    setInterest(null);
    if (!draft?.participant_id || !draft.event_id || tab === 'regular') return;
    let alive = true;
    api.interest(role, draft.participant_id, draft.event_id).then((r) => alive && setInterest(r)).catch(() => undefined);
    return () => { alive = false; };
  }, [role, draft?.participant_id, draft?.event_id, tab]); // eslint-disable-line react-hooks/exhaustive-deps

  async function act(fn: () => Promise<string>) {
    setBusy(true);
    try {
      const msg = await fn();
      await reload();
      setToast(msg);
    } catch (e) {
      setToast(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  const regenerate = () => {
    if (!draft || !window.confirm('새 초안으로 바꿉니다. 지금 내용은 수정 이력에 남고, 승인은 다시 받아야 합니다. 계속할까요?')) return;
    void act(async () => { await api.regenerateDraft(role, draft.id); return '초안을 다시 만들었습니다. 승인은 다시 받아야 합니다.'; });
  };
  const approve = () => draft && void act(async () => { await api.approveDraft(role, draft.id); return '승인했습니다.'; });
  const generate = () => void act(async () => {
    const r = await api.generateDrafts(role, tab === 'regular' ? { kind: tab, issue_date: currentIssue } : { kind: tab, event_id: eventId });
    return `초안을 생성했습니다 · ${Object.entries(r).map(([k, v]) => `${k} ${v}`).join(' · ')}`;
  });

  const canApprove = isHead && !!draft && draft.status === 'ready' && !draft.approved_at && !draft.sent_at;

  return (
    <Layout
      sidebar={<Sidebar eventCount={data.monitor.length} route="drafts" onNavigate={onNavigate} />}
      topbar={<Topbar route="drafts" alertCount={attention} onAlerts={() => setFilter('attention')} />}
    >
      <div className="page-header">
        <div>
          <h1>메일 초안</h1>
          <p>AI 초안 생성 후 내부에서 이름·이메일을 결합합니다 · 정책 검사 통과 후 승인 요청</p>
        </div>
        <div className="actions">
          {tab === 'regular' ? (
            <select className="select" aria-label="회차 선택" value={currentIssue} onChange={(e) => setIssue(e.target.value)}>
              {issues.map((i) => <option key={i} value={i}>{i} 회차</option>)}
            </select>
          ) : (
            <select className="select" aria-label="행사 선택" value={eventId} onChange={(e) => { setEventId(e.target.value); setSelectedKey(null); }}>
              {data.monitor.map((m) => <option key={m.event_id} value={m.event_id}>{m.event_id} · {m.name}</option>)}
            </select>
          )}
          <button type="button" className="top-btn green" disabled={!canEdit || !draft || !!draft.sent_at || busy} onClick={regenerate}>재생성</button>
          <button type="button" className="btn" disabled={!preview} onClick={() => setShowPreview(true)}>미리보기</button>
          <button
            type="button" className="btn primary" disabled={!canApprove || busy} onClick={approve}
            title={isHead ? undefined : '승인 큐 연동 전에는 본부장이 직접 승인합니다'}
          >
            {isHead ? '승인' : '승인 요청'}
          </button>
        </div>
      </div>

      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.kind} role="tab" type="button" aria-selected={tab === t.kind} className={`tab${tab === t.kind ? ' on' : ''}`}
            onClick={() => { setTab(t.kind); setSelectedKey(null); setFilter('all'); }}>
            {t.label} <span className="n">{counts[t.kind]}</span>
          </button>
        ))}
      </div>

      {status === 'error' && <div className="notice err" role="alert" style={{ marginTop: 20 }}>{error}</div>}
      {status === 'loading' && <div className="empty">불러오는 중…</div>}

      {status === 'ready' && (
        <>
          {tab === 'thank_you' && (
            <ThankYouOps m={monitor} approvedCount={approvedCount} selected={[...checked]} onClearSelection={() => setChecked(new Set())}
              onDone={(msg) => { void reload(); setToast(msg); }} />
          )}
          {rows.length === 0 ? (
            <div className="card empty" style={{ marginTop: 20 }}>
              {tab === 'regular' ? '정기 콘텐츠 회차가 없습니다.' : '이 행사에는 아직 초안이 없습니다.'}
              {canEdit && (tab !== 'regular' || currentIssue) && <div><button type="button" className="btn primary" style={{ marginTop: 12 }} disabled={busy} onClick={generate}>초안 생성</button></div>}
            </div>
          ) : (
            <div className="grid3">
              <DraftList rows={rows} names={data.names} summary={sum} selected={row?.key ?? null} filter={filter} onFilter={setFilter} onSelect={setSelectedKey}
                checkable={tab === 'thank_you' && !!monitor?.auto_send} checked={checked}
                onCheck={(id) => setChecked((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; })}
                onCheckAll={(ids, on) => setChecked((s) => { const n = new Set(s); ids.forEach((id) => (on ? n.add(id) : n.delete(id))); return n; })} />
              <DraftEditor row={row} preview={preview} names={data.names} onSaved={() => { void reload(); setToast('수정했습니다. 정책 검사를 다시 했고, 승인은 다시 받아야 합니다.'); }} onGenerate={generate} />
              <div className="side">
                <PolicyCheckCard draft={draft} />
                <JudgementCard draft={draft} preview={preview} interest={interest} />
              </div>
            </div>
          )}
        </>
      )}

      {showPreview && preview && <PreviewModal p={preview} participantId={draft?.participant_id ?? null} names={data.names} onClose={() => setShowPreview(false)} />}
      {toast && <div className="toast" role="status">{toast}</div>}
    </Layout>
  );
}
