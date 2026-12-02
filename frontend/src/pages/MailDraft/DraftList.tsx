import { useState } from 'react';
import { ROW_LABEL, isSelectable, personLabel, type Names, type Row, type RowKind } from '../../lib/drafts';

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
  /** 일괄 선택(감사 메일 탭): 체크한 초안 id */
  checkable?: boolean;
  checked?: Set<number>;
  onCheck?: (id: number) => void;
  onCheckAll?: (ids: number[], on: boolean) => void;
}

const LIMIT = 200;

export function DraftList({ rows, names, summary, selected, filter, onFilter, onSelect, checkable, checked, onCheck, onCheckAll }: Props) {
  const [showAll, setShowAll] = useState(false);
  const shown = rows.filter((r) => (filter === 'all' ? true : filter === 'attention' ? isAttention(r.kind) : r.kind === filter));
  const visible = showAll ? shown : shown.slice(0, LIMIT);
  const attention = rows.filter((r) => isAttention(r.kind)).length;
  const selectableIds = shown.filter(isSelectable).map((r) => (r.draft as { id: number }).id);
  const allOn = selectableIds.length > 0 && selectableIds.every((id) => checked?.has(id));

  return (
    <section className="card list-card" aria-label="발송 대상">
      <h2 className="list-title">대상 {summary.target}명 · 발송 {summary.send} / 제외 {summary.excluded}</h2>
      <div className="list-filter">
        <select aria-label="목록 필터" value={filter} onChange={(e) => onFilter(e.target.value as Filter)}>
          {FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}{f.value === 'attention' ? ` ${attention}` : ''}</option>)}
        </select>
        {checkable && (
          <label className="check-all">
            <input type="checkbox" checked={allOn} disabled={selectableIds.length === 0}
              onChange={(e) => onCheckAll?.(selectableIds, e.target.checked)} aria-label="현재 목록 전체 선택" />
            전체 선택 {selectableIds.length}
          </label>
        )}
      </div>
      <div className="list-body" role="list" aria-label="발송 대상 목록">
        {visible.length === 0 && <div className="empty small">조건에 맞는 대상이 없습니다.</div>}
        {visible.map((r) => {
          const b = ROW_LABEL[r.kind];
          const id = r.draft?.id;
          return (
            <div key={r.key} role="listitem" className={`person-row${r.key === selected ? ' sel' : ''}`}>
              {checkable && (
                <input type="checkbox" className="row-check" aria-label={`${personLabel(r.participantId, names)} 선택`}
                  disabled={!isSelectable(r)} checked={id !== undefined && !!checked?.has(id)} onChange={() => id !== undefined && onCheck?.(id)} />
              )}
              <button type="button" className="person-main" onClick={() => onSelect(r.key)}>
                <span>
                  <b>{personLabel(r.participantId, names)}</b>
                  <small>{r.sub}</small>
                </span>
                <span className={`pill ${b.cls}`}>{b.label}</span>
              </button>
            </div>
          );
        })}
        {!showAll && shown.length > LIMIT && (
          <button type="button" className="link more" onClick={() => setShowAll(true)}>{shown.length - LIMIT}명 더 보기</button>
        )}
      </div>
    </section>
  );
}
