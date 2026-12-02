import { useState } from 'react';
import { api } from '../../api/endpoints';
import type { ThankYouMonitor } from '../../api/types';
import { useRole } from '../../context/RoleContext';
import { fmtSchedule } from '../../lib/drafts';
import { errorText } from '../InterestContent/useInterestData';

const STATE_CLS: Record<string, string> = {
  '발송 완료': 'teal', '발송 대기': 'green', '승인 대기': 'warn', '승인 지연': 'red', '발송 지연': 'red', '일부 누락': 'red', 미생성: 'red',
};

/** 감사 메일 탭 전용: 발표 자료 강사 승인(FR-060), 문안 일괄 승인, 가상 발송, 누락·지연(FR-062·063) */
interface OpsProps {
  m: ThankYouMonitor | undefined;
  approvedCount: number;
  selected: number[]; // 목록에서 체크한 초안 id
  onClearSelection: () => void;
  onDone: (msg: string) => void;
}

export function ThankYouOps({ m, approvedCount, selected, onClearSelection, onDone }: OpsProps) {
  const { role, canEdit } = useRole();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!m) return null;

  async function run(fn: () => Promise<string>) {
    setBusy(true);
    setError('');
    try { onDone(await fn()); } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  }
  const isHead = role === 'head';
  // 선택 일괄·자동 발송을 모르는 이전 서버는 draft_ids 를 무시하고 행사 전체를 처리해 버린다 → 그런 서버에서는 해당 기능을 막는다
  const legacy = !m.auto_send;
  const auto = m.auto_send ?? { event_id: m.event_id, enabled: false, updated_by: null, last_run_at: null, last_result: null };
  const sendSummary = (r: Record<string, number | undefined>) =>
    `가상 발송 ${r.sent ?? 0}건 · 미승인 ${r.not_approved ?? 0}건 · 예정 시각 전 ${r.not_due ?? 0}건 · 막힘 ${r.blocked ?? 0}건`;

  return (
    <section className="ops" aria-label="감사 메일 운영">
      <div className="ops-row">
        <span className={`pill ${STATE_CLS[m.state] ?? 'gray'}`}>{m.state}</span>
        <span className="muted">발송 예정 {fmtSchedule(m.scheduled_send_at)} · 승인 {approvedCount}/{m.drafts} · 보냄(가상) {m.sent}</span>
        <label className="toggle" title="강사가 발표 자료 공유에 동의한 경우에만 자료 링크를 넣습니다">
          <input
            type="checkbox" checked={m.materials_approved} disabled={!canEdit || busy}
            onChange={(e) => {
              const next = e.target.checked; // 서버 응답을 기다리는 동안 값이 되돌려지므로 클릭 시점 값을 먼저 잡는다
              void run(async () => {
                await api.setMaterialsApproval(role, m.event_id, next, '화면에서 기록');
                return next ? '발표 자료 공유를 승인으로 기록했고 초안에 자료 링크를 넣었습니다.' : '발표 자료 승인을 해제해 초안에서 자료 링크를 뺐습니다. 메일 승인은 다시 받아야 합니다.';
              });
            }}
          />
          강사 발표 자료 동의
        </label>
        <span className="spacer" />
        <button type="button" className="btn" disabled={!isHead || busy} title={isHead ? undefined : '승인은 본부장이 합니다'}
          onClick={() => void run(async () => { const r = await api.approveThankYou(role, m.event_id); return `문안 ${r.approved ?? 0}건 승인 · 한 통씩 확인 ${r.needs_individual ?? 0}건 남음 · 승인 불가 ${r.not_ready ?? 0}건`; })}>
          문안 일괄 승인
        </button>
        <button type="button" className="btn" disabled={!isHead || busy} title="실제 메일은 보내지 않고 발송 처리만 기록합니다"
          onClick={() => void run(async () => { const r = await api.virtualSend(role, m.event_id); return `가상 발송 ${r.sent ?? 0}건 · 미승인 ${r.not_approved ?? 0}건 · 발송일 전 ${r.not_due ?? 0}건 · 막힘 ${r.blocked ?? 0}건`; })}>
          가상 발송
        </button>
      </div>
      {legacy && <div className="notice">서버가 선택 일괄 처리·예약 자동 발송을 아직 지원하지 않습니다. 백엔드를 업데이트하면 사용할 수 있습니다.</div>}
      {selected.length > 0 && !legacy && (
        <div className="bulk" role="group" aria-label="선택한 초안 일괄 처리">
          <b>선택 {selected.length}건</b>
          <button type="button" className="btn" disabled={!isHead || busy} title={isHead ? undefined : '승인은 본부장이 합니다'}
            onClick={() => void run(async () => { const r = await api.approveThankYou(role, m.event_id, selected); onClearSelection(); return `선택 승인 ${r.approved ?? 0}건 · 한 통씩 확인 ${r.needs_individual ?? 0}건 남음 · 승인 불가 ${r.not_ready ?? 0}건`; })}>
            선택 승인
          </button>
          <button type="button" className="btn" disabled={!isHead || busy} title="승인된 것 중 예정 시각이 지난 것만 가상 발송합니다"
            onClick={() => void run(async () => { const r = await api.virtualSend(role, m.event_id, selected); onClearSelection(); return `선택 ${sendSummary(r)}`; })}>
            선택 가상 발송
          </button>
          <button type="button" className="link" onClick={onClearSelection}>선택 해제</button>
        </div>
      )}
      {!legacy && (
      <div className="auto" aria-label="예약 자동 발송">
        <label className="toggle" title="켜 두면 서버가 정기적으로 점검해, 승인된 초안 중 예정 시각이 지난 것을 자동으로 가상 발송합니다. 승인은 자동으로 하지 않습니다.">
          <input type="checkbox" checked={auto.enabled} disabled={!isHead || busy}
            onChange={(e) => { const next = e.target.checked; void run(async () => { await api.setAutoSend(role, m.event_id, next); return next ? '예약 자동 발송을 켰습니다. 승인된 초안만 예정 시각에 가상 발송됩니다.' : '예약 자동 발송을 껐습니다.'; }); }} />
          예약 자동 발송 (승인된 초안만 · 예정 시각에)
        </label>
        <span className="muted">
          {auto.enabled ? '켜짐' : '꺼짐'}
          {auto.last_run_at ? ` · 마지막 점검 ${fmtSchedule(auto.last_run_at)} · 발송 ${auto.last_result?.sent ?? 0}건 · 승인 대기 ${auto.last_result?.not_approved ?? 0}건` : ''}
        </span>
        {isHead && auto.enabled && (
          <button type="button" className="link" disabled={busy}
            onClick={() => void run(async () => { const r = await api.runAutoSend(role); const mine = r.find((x) => x.event_id === m.event_id); return `자동 발송 점검 완료 · ${mine ? sendSummary(mine as Record<string, number>) : '이 행사는 점검 대상이 아닙니다'}`; })}>
            지금 점검
          </button>
        )}
      </div>
      )}
      {m.issues.length > 0 && <ul className="issues" aria-label="담당자 확인 필요">{m.issues.map((i) => <li key={i}>{i}</li>)}</ul>}
      {error && <div className="notice err" role="alert">{error}</div>}
    </section>
  );
}
