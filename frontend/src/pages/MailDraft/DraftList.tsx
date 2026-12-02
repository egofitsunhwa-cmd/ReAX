import { useState } from 'react';
import { ROW_LABEL, personLabel, type Names, type Row, type RowKind } from '../../lib/drafts';

export type Filter = 'all' | 'attention' | RowKind;
const FILTERS: { value: Filter; label: string }[] = [
  { value: 'all', label: '전체' }, { value: 'attention', label: '확인 필요' }, { value: 'send', label: '발송' },
  { value: 'sent', label: '보냄(가상)' }, { value: 'excluded', label: '제외' },
];
export const isAttention = (k: RowKind) => k === 'missing' || k === 'limited' || k === 'individual';

interface Props {
  rows: Row[];
  names: Names;
  summary: { target: number; send: number; excluded: number };
  selected: string | null;
  filter: Filter;
  onFilter: (f: Filter) => void;
  onSelect: (key: string) => void;
}

const LIMIT = 200;

export function DraftList({ rows, names, summary, selected, filter, onFilter, onSelect }: Props) {
  const [showAll, setShowAll] = useState(false);
  const shown = rows.filter((r) => (filter === 'all' ? true : filter === 'attention' ? isAttention(r.kind) : r.kind === filter));
  const visible = showAll ? shown : shown.slice(0, LIMIT);
  const attention = rows.filter((r) => isAttention(r.kind)).length;

  return (
    <section className="card list-card" aria-label="발송 대상">
      <h2 className="list-title">대상 {summary.target}명 · 발송 {summary.send} / 제외 {summary.excluded}</h2>
      <div className="list-filter">
        <select aria-label="목록 필터" value={filter} onChange={(e) => onFilter(e.target.value as Filter)}>
          {FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}{f.value === 'attention' ? ` ${attention}` : ''}</option>)}
        </select>
      </div>
      <div className="list-body" role="list" aria-label="발송 대상 목록">
        {visible.length === 0 && <div className="empty small">조건에 맞는 대상이 없습니다.</div>}
        {visible.map((r) => {
          const b = ROW_LABEL[r.kind];
          return (
            <button key={r.key} type="button" role="listitem" className={`person-row${r.key === selected ? ' sel' : ''}`} onClick={() => onSelect(r.key)}>
              <span>
                <b>{personLabel(r.participantId, names)}</b>
                <small>{r.sub}</small>
              </span>
              <span className={`pill ${b.cls}`}>{b.label}</span>
            </button>
          );
        })}
        {!showAll && shown.length > LIMIT && (
          <button type="button" className="link more" onClick={() => setShowAll(true)}>{shown.length - LIMIT}명 더 보기</button>
        )}
      </div>
    </section>
  );
}
