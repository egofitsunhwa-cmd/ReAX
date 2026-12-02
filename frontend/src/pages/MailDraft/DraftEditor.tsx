import { useEffect, useState } from 'react';
import { api } from '../../api/endpoints';
import type { Draft, DraftPreview } from '../../api/types';
import { useRole } from '../../context/RoleContext';
import { fmtSchedule, maskedTo, type Names, type Row } from '../../lib/drafts';
import { errorText } from '../InterestContent/useInterestData';

/** "이음러닝 마케팅본부장 김본부 <a@b>" → "김본부 <a@b> (가상)" (직함은 칸 폭 때문에 줄이고, 실제 발송이 아님을 표시) */
function senderText(from: string): string {
  const email = from.match(/<(.*)>/)?.[1] ?? '';
  const name = from.replace(/\s*<.*>/, '').replace(/^이음러닝\s*(마케팅본부장)?\s*/, '').trim() || '이음러닝';
  return `${name} <${email}> (가상)`;
}

interface Props {
  row: Row | null;
  preview: DraftPreview | null;
  names: Names;
  onSaved: (d: Draft) => void;
  onGenerate: () => void;
}

export function DraftEditor({ row, preview, names, onSaved, onGenerate }: Props) {
  const { role, canEdit } = useRole();
  const d = row?.draft ?? null;
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setSubject(d?.subject ?? '');
    setBody(d?.body ?? '');
    setError('');
  }, [d?.id, d?.version]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!row) return <section className="card pad editor"><p className="muted">왼쪽에서 대상을 선택하세요.</p></section>;
  if (!d) {
    return (
      <section className="card pad editor" aria-label="초안">
        <p className="muted">이 대상에게는 메일 초안이 없습니다.</p>
        <div className="notice">{row.sub}</div>
        {row.kind === 'missing' && canEdit && (
          <div className="btn-row" style={{ justifyContent: 'flex-start' }}>
            <button type="button" className="btn primary" onClick={onGenerate}>초안 다시 생성</button>
          </div>
        )}
      </section>
    );
  }

  const locked = !!d.sent_at || d.status === 'excluded' || !canEdit;
  const dirty = subject !== d.subject || body !== d.body;

  async function save() {
    if (!d) return;
    setBusy(true);
    setError('');
    try {
      onSaved(await api.editDraft(role, d.id, { subject, body }));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card pad editor" aria-label="초안">
      <label className="l first" htmlFor="f-from">발신자</label>
      <input id="f-from" className="field" readOnly value={preview ? senderText(preview.from) : ''} />
      <label className="l" htmlFor="f-to">받는 사람</label>
      <input id="f-to" className="field" readOnly value={preview ? maskedTo(preview.to, d.participant_id, names) : ''} />
      <label className="l" htmlFor="f-subject">제목</label>
      <input id="f-subject" className="field" value={subject} readOnly={locked} onChange={(e) => setSubject(e.target.value)} />
      <label className="l" htmlFor="f-body">본문</label>
      <textarea id="f-body" className="field body" value={body} readOnly={locked} onChange={(e) => setBody(e.target.value)} />
      <p className="muted hint">본문의 {'{{호칭}}'}·{'{{발신자}}'}는 미리보기에서만 실제 이름으로 바뀝니다. 이름·이메일은 목록과 이 화면에 저장하지 않습니다.</p>

      <div className="chips">
        <span className="pill gray">v{d.version}{d.edited_by ? ` · ${d.edited_by} 수정` : ''}</span>
        {d.scheduled_send_at && <span className="pill gray">발송 예정 {fmtSchedule(d.scheduled_send_at)}</span>}
        {d.sent_at ? <span className="pill teal">보냄(가상) {fmtSchedule(d.sent_at.replace(' ', 'T'))}</span>
          : d.approved_at ? <span className="pill green">승인됨 · {d.approved_by}</span> : d.status === 'ready' ? <span className="pill warn">승인 전</span> : null}
        {d.delay_reason && <span className="pill red">{d.delay_reason} {d.overdue_days}일</span>}
      </div>
      {d.reasons.length > 0 && (
        <ul className="reasons" aria-label="담당자 확인 사유">
          {d.reasons.map((r) => <li key={r}>{r}</li>)}
        </ul>
      )}
      {error && <div className="notice err" role="alert">{error}</div>}
      {!canEdit && <div className="notice">영업팀장 권한으로는 수정할 수 없습니다.</div>}
      {d.sent_at && <div className="notice">가상 발송이 끝난 초안은 수정·재생성할 수 없습니다.</div>}
      <div className="btn-row">
        <button type="button" className="btn" disabled={locked || !dirty || busy} onClick={() => void save()}>
          {busy ? '저장 중…' : '수정 저장'}
        </button>
      </div>
    </section>
  );
}
