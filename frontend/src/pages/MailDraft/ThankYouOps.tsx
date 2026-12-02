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
export function ThankYouOps({ m, approvedCount, onDone }: { m: ThankYouMonitor | undefined; approvedCount: number; onDone: (msg: string) => void }) {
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
      {m.issues.length > 0 && <ul className="issues" aria-label="담당자 확인 필요">{m.issues.map((i) => <li key={i}>{i}</li>)}</ul>}
      {error && <div className="notice err" role="alert">{error}</div>}
    </section>
  );
}
