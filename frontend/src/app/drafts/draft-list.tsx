"use client";

import { useState } from "react";

import { Chip, type ChipTone } from "@/components/chip";
import {
  ROW_LABEL,
  isSelectable,
  personLabel,
  type Names,
  type Row,
  type RowKind,
} from "@/lib/b/drafts";

export type Filter = "all" | "attention" | RowKind;
const FILTERS: { value: Filter; label: string }[] = [
  { value: "all", label: "전체" },
  { value: "attention", label: "확인 필요" },
  { value: "send", label: "발송" },
  { value: "sent", label: "보냄(가상)" },
  { value: "excluded", label: "제외" },
];
export const isAttention = (k: RowKind) =>
  k === "missing" || k === "limited" || k === "held" || k === "individual";

const TONE: Record<string, ChipTone> = {
  green: "brand",
  red: "danger",
  warn: "warn",
  gray: "neutral",
  teal: "teal",
};
const LIMIT = 200;

export function DraftList({
  rows,
  names,
  summary,
  selected,
  filter,
  onFilter,
  onSelect,
  checkable,
  checked,
  onCheck,
  onCheckAll,
}: {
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
}) {
  const [showAll, setShowAll] = useState(false);
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const shown = rows
    .filter((r) => (filter === "all" ? true : filter === "attention" ? isAttention(r.kind) : r.kind === filter))
    .filter((r) => !q || personLabel(r.participantId, names).toLowerCase().includes(q));
  const visible = showAll ? shown : shown.slice(0, LIMIT);
  const attention = rows.filter((r) => isAttention(r.kind)).length;
  const selectableIds = shown.filter(isSelectable).map((r) => (r.draft as { id: number }).id);
  const allOn = selectableIds.length > 0 && selectableIds.every((id) => checked?.has(id));

  return (
    <section aria-label="발송 대상" className="rounded-xl border border-ds-line bg-ds-surface px-4 pt-4 pb-2">
      <h2 className="mb-2 text-base leading-[22px] font-bold text-ds-strong">
        대상 {summary.target}명 · 발송 {summary.send} / 제외 {summary.excluded}
      </h2>
      <input
        type="search"
        aria-label="대상자 이름 검색"
        placeholder="이름으로 검색"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="mb-2 h-9 w-full rounded-lg border border-ds-line bg-white px-3 text-[13px] text-ds-strong"
      />
      {q && <p className="mb-1 text-xs text-ds-muted">검색 결과 {shown.length}명</p>}
      <div className="mb-1 flex items-center">
        <select
          aria-label="목록 필터"
          value={filter}
          onChange={(e) => onFilter(e.target.value as Filter)}
          className="h-7 rounded-lg border border-ds-line bg-ds-surface px-2 text-xs text-ds-text"
        >
          {FILTERS.map((f) => (
            <option key={f.value} value={f.value}>
              {f.label}
              {f.value === "attention" ? ` ${attention}` : ""}
            </option>
          ))}
        </select>
        {checkable && (
          <label className="ml-3 inline-flex items-center gap-1.5 text-xs text-ds-text">
            <input
              type="checkbox"
              checked={allOn}
              disabled={selectableIds.length === 0}
              onChange={(e) => onCheckAll?.(selectableIds, e.target.checked)}
              aria-label="현재 목록 전체 선택"
            />
            전체 선택 {selectableIds.length}
          </label>
        )}
      </div>
      <div role="list" aria-label="발송 대상 목록" className="max-h-[620px] overflow-auto">
        {visible.length === 0 && (
          <p className="py-[18px] text-center text-[13px] text-ds-muted">조건에 맞는 대상이 없습니다.</p>
        )}
        {visible.map((r) => {
          const b = ROW_LABEL[r.kind];
          const id = r.draft?.id;
          return (
            <div
              key={r.key}
              role="listitem"
              className={`flex items-stretch border-b border-ds-line last:border-b-0 ${r.key === selected ? "bg-ds-brand-50" : "hover:bg-gray-50"}`}
            >
              {checkable && (
                <input
                  type="checkbox"
                  className="mr-1 ml-1.5 self-center"
                  aria-label={`${personLabel(r.participantId, names)} 선택`}
                  disabled={!isSelectable(r)}
                  checked={id !== undefined && !!checked?.has(id)}
                  onChange={() => id !== undefined && onCheck?.(id)}
                />
              )}
              <button
                type="button"
                onClick={() => onSelect(r.key)}
                className="flex min-w-0 flex-1 items-center justify-between gap-2 px-1.5 py-2.5 text-left"
              >
                <span className="min-w-0">
                  <b className="block text-sm leading-5 font-medium text-ds-strong">
                    {personLabel(r.participantId, names)}
                  </b>
                  <small className="block text-xs leading-4 text-ds-muted">{r.sub}</small>
                </span>
                <Chip tone={TONE[b.cls]}>{b.label}</Chip>
              </button>
            </div>
          );
        })}
        {!showAll && shown.length > LIMIT && (
          <button
            type="button"
            onClick={() => setShowAll(true)}
            className="mx-auto my-2.5 block text-xs text-ds-info-500"
          >
            {shown.length - LIMIT}명 더 보기
          </button>
        )}
      </div>
    </section>
  );
}
