"use client";

import { useEffect, useRef, useState } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";

import { ExclusionsToggle } from "./exclusions";
import { ago, dueDetail, dueLabel, methodLabel, recipientLine } from "./format";
import type { KindPermission, QueueGroup, QueueItem } from "./types";

const METHOD_TONE = { 공통: "info", 일괄: "violet", 개별: "warn" } as const;

export function MethodChip({ item }: { item: QueueItem }) {
  const m = methodLabel(item);
  return <Chip tone={METHOD_TONE[m]}>{m}</Chip>;
}

export function CheckChip({ warnings }: { warnings: number }) {
  return warnings ? <Chip tone="warn">경고 {warnings}</Chip> : <Chip tone="teal">통과</Chip>;
}

/** 기한: 칩(승인 지연·D-n) 아래에 언제 보낼 예정이었는지와 며칠 지났는지 */
export function DueChip({ item, asOf }: { item: QueueItem; asOf: string }) {
  const d = dueLabel(item, asOf);
  if (!d) return <span className="text-ds-muted">-</span>;
  const detail = dueDetail(item, asOf);
  return (
    <div className="flex flex-col items-start gap-0.5">
      {d.late ? <Chip tone="danger">{d.text}</Chip> : <span className="tabular-nums">{d.text}</span>}
      {detail && <span className="text-[11px] whitespace-nowrap text-ds-muted tabular-nums">{detail}</span>}
    </div>
  );
}

export type RowActions = {
  onPreview: (item: QueueItem) => void;
  onReject: (item: QueueItem) => void;
  onApproveOne: (item: QueueItem) => void;
};

/** 체크박스 상태. onCheck 가 없으면 고를 수 없고, hint 로 이유를 보여 준다. */
export type RowSelect = { checked: boolean; onCheck?: (v: boolean) => void; hint?: string };

export type AllState = "all" | "some" | "none";

/** 전체 선택 체크박스 (일부만 골랐으면 '-' 모양) */
export function AllCheckbox({ state, disabled, onChange, label }: {
  state: AllState; disabled: boolean; onChange: (v: boolean) => void; label: string;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => { if (ref.current) ref.current.indeterminate = state === "some"; }, [state]);
  return (
    <input ref={ref} type="checkbox" className="size-4 accent-ds-brand-500 disabled:cursor-not-allowed disabled:opacity-40"
      checked={state === "all"} disabled={disabled} onChange={(e) => onChange(e.target.checked)} aria-label={label} />
  );
}

const small = "whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-50";

/** 메일 한 줄: 체크 · 유형 · 메일·대상 · 승인 방식 · 검사 · 요청자(언제) · 기한 · 미리보기 · 승인/반려 */
export function MailRow({
  item, asOf, now, perm, select, actions, showEvent, seen,
}: {
  item: QueueItem; asOf: string; now: string; perm: KindPermission; select?: RowSelect;
  actions: RowActions; showEvent?: boolean; seen?: boolean;
}) {
  // 영업 진행 중 보류는 본부장(대리 아님)만 한 통씩 풀 수 있다
  const canAct = item.sales_hold ? perm.individual && !perm.delegated : item.individual ? perm.individual : perm.batch;
  const approveLabel = item.sales_hold ? "영업 중이지만 보내기" : perm.delegated ? "대리 승인" : "승인";
  return (
    <tr className={`border-b border-ds-line align-top last:border-0 ${select?.checked ? "bg-ds-brand-50/60" : ""}`}>
      <td className="w-9 py-3 pl-4">
        {/* 한 통씩 확인할 메일(FR-113·114)은 미리보기로 한 통씩 본 뒤에만 고를 수 있다 */}
        {select && (
          <span title={select.onCheck ? undefined : select.hint} className="inline-flex">
            <input type="checkbox" className="size-4 accent-ds-brand-500 disabled:cursor-not-allowed disabled:opacity-40"
              checked={select.checked} disabled={!select.onCheck} onChange={(e) => select.onCheck?.(e.target.checked)}
              aria-label={`${item.subject} 선택`} />
          </span>
        )}
      </td>
      <td className="py-3 pr-3 whitespace-nowrap">{item.kind_label}</td>
      <td className="min-w-64 py-3 pr-3">
        <p className="font-medium text-ds-strong">{item.subject}</p>
        <p className="text-xs text-ds-muted">
          {recipientLine(item)}{showEvent && item.event_name ? ` · ${item.event_name}` : ""}
        </p>
        {item.personalization.length > 0 && (
          <p className="mt-1 text-xs text-ds-muted">맞춘 이유: {item.personalization.join(" · ")}</p>
        )}
        {item.individual && <p className="mt-1 text-xs text-ds-warn-600">{item.individual_reasons.join(" / ")}</p>}
      </td>
      <td className="py-3 pr-3">
        <div className="flex flex-col items-start gap-1">
          <MethodChip item={item} />
          {item.sales_hold && <Chip tone="danger">보류 · 영업팀에 넘어감</Chip>}
        </div>
      </td>
      <td className="py-3 pr-3"><CheckChip warnings={item.policy_warnings} /></td>
      <td className="py-3 pr-3 whitespace-nowrap text-ds-muted">
        {item.requested_by}
        <span className="block text-[11px] tabular-nums" title={item.requested_at}>{ago(item.requested_at, now)} 요청</span>
      </td>
      <td className="py-3 pr-3"><DueChip item={item} asOf={asOf} /></td>
      <td className="py-3 pr-3 whitespace-nowrap">
        <button type="button" className={`${small} text-ds-brand-600`} onClick={() => actions.onPreview(item)}>미리보기</button>
        {item.individual && seen && <span className="block px-2.5 text-[11px] text-ds-muted">확인함</span>}
      </td>
      <td className="py-3 pr-4 text-right whitespace-nowrap">
        {canAct ? (
          <div className="flex justify-end gap-1">
            <button type="button" className={`${small} border border-ds-line bg-ds-surface`} onClick={() => actions.onReject(item)}>반려</button>
            {item.individual && (
              <button type="button" className={`${small} bg-ds-brand-500 text-white`} onClick={() => actions.onApproveOne(item)}>
                {approveLabel}
              </button>
            )}
          </div>
        ) : (
          <span title={perm.reason ?? undefined}><Chip>본부장 승인 대기</Chip></span>
        )}
      </td>
    </tr>
  );
}

const HEAD = ["", "유형", "메일 · 대상", "승인 방식", "정책 검사", "요청자", "기한", "", ""];

/** 표. selectAll 을 주면 맨 앞 칸에 전체 선택 체크박스 (고를 수 있는 메일만 한꺼번에) */
export function MailTable({ children, selectAll }: {
  children: React.ReactNode;
  selectAll?: { state: AllState; disabled: boolean; onChange: (v: boolean) => void; label: string };
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-ds-line text-left text-xs text-ds-muted">
            {HEAD.map((h, i) => (
              <th key={i} className={`py-2.5 pr-3 font-medium whitespace-nowrap ${i === 0 ? "w-9 pl-4" : ""}`}>
                {i === 0 && selectAll ? <AllCheckbox {...selectAll} /> : h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

/** 행사 + 메일 종류 묶음 (FR-111·112). 처음부터 펼쳐서 무엇이 승인되는지 보이고, 체크를 풀면 이번 묶음에서 빠진다.
 *  한 통씩 확인할 메일은 여기 넣지 않고 아래 '한 통씩 확인'에만 보인다 (같은 메일이 두 번 나오지 않게). */
export function GroupBlock({
  group, items, asOf, now, perm, excluded, onToggle, onToggleAll, onApproveGroup, actions,
}: {
  group: QueueGroup; items: QueueItem[]; asOf: string; now: string; perm: KindPermission; excluded: Set<number>;
  onToggle: (id: number, keep: boolean) => void; onToggleAll: (keep: boolean) => void;
  onApproveGroup: () => void; actions: RowActions;
}) {
  const [open, setOpen] = useState(true);
  const batch = items.filter((i) => !i.individual);
  const picked = batch.filter((i) => !excluded.has(i.draft_id)).length;
  const allState: AllState = picked === 0 ? "none" : picked === batch.length ? "all" : "some";
  const late = items.some((i) => dueLabel(i, asOf)?.late);
  const method = group.kind === "thank_you" ? "공통" : "일괄";
  const issueDates = new Set(items.map((i) => i.issue_date).filter(Boolean));
  const issueDate = ["regular", "newsletter"].includes(group.kind) && issueDates.size === 1 ? [...issueDates][0]! : undefined;
  return (
    <div className="rounded-xl border border-ds-line bg-ds-surface">
      <div className="flex flex-wrap items-center gap-2.5 px-4 py-3.5">
        {perm.batch && (
          <AllCheckbox state={allState} disabled={!batch.length} onChange={onToggleAll}
            label={`${group.event_name ?? "정기"} ${group.kind_label} 묶음 전체 선택`} />
        )}
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="flex items-center gap-2 text-left"
          aria-label={`${group.event_name ?? "정기"} ${group.kind_label} ${group.count}통 ${open ? "접기" : "펼치기"}`}>
          <span aria-hidden className="inline-block w-3 text-ds-muted">{open ? "▾" : "▸"}</span>
          <span className="font-medium text-ds-strong">{group.event_name ?? "정기"}</span>
          <span className="text-ds-muted">· {group.kind_label} · {group.count}통</span>
        </button>
        <Chip tone={METHOD_TONE[method]}>{method} {batch.length}</Chip>
        {group.individual > 0 && <Chip tone="warn">개별 {group.individual}통은 아래 한 통씩 확인에</Chip>}
        {late && <Chip tone="danger">지연</Chip>}
        <div className="ml-auto">
          {perm.batch ? (
            <button type="button" className={button.primary} disabled={!picked} onClick={onApproveGroup}>
              {perm.delegated ? "묶음 대리 승인" : "묶음 승인"} {picked}통
            </button>
          ) : (
            <span title={perm.reason ?? undefined}><Chip>본부장 승인 대기</Chip></span>
          )}
        </div>
      </div>
      {open && batch.length > 0 && (
        <div className="border-t border-ds-line">
          <MailTable>
            {batch.map((it) => (
              <MailRow key={it.draft_id} item={it} asOf={asOf} now={now} perm={perm} actions={actions}
                select={perm.batch ? { checked: !excluded.has(it.draft_id), onCheck: (v) => onToggle(it.draft_id, v) } : undefined} />
            ))}
          </MailTable>
        </div>
      )}
      {/* FR-106 제외 N명 → 사람별 사유: 행사 메일은 행사로, 정기 콘텐츠·뉴스레터는 회차(발행일 하나일 때)로 */}
      {group.event_id && ["thank_you", "custom", "answer"].includes(group.kind) ? (
        <ExclusionsToggle eventId={group.event_id} kind={group.kind} />
      ) : issueDate ? (
        <ExclusionsToggle issueDate={issueDate} kind={group.kind} />
      ) : null}
    </div>
  );
}
