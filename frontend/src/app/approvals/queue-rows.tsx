"use client";

import { useState } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";

import { ExclusionsToggle } from "./exclusions";
import { dueLabel, methodLabel, recipientLine } from "./format";
import type { KindPermission, QueueGroup, QueueItem } from "./types";

const METHOD_TONE = { 공통: "info", 일괄: "violet", 개별: "warn" } as const;

export function MethodChip({ item }: { item: QueueItem }) {
  const m = methodLabel(item);
  return <Chip tone={METHOD_TONE[m]}>{m}</Chip>;
}

export function CheckChip({ warnings }: { warnings: number }) {
  return warnings ? <Chip tone="warn">경고 {warnings}</Chip> : <Chip tone="teal">통과</Chip>;
}

export function DueChip({ item, asOf }: { item: QueueItem; asOf: string }) {
  const d = dueLabel(item, asOf);
  if (!d) return <span className="text-ds-muted">-</span>;
  return d.late ? <Chip tone="danger">{d.text}</Chip> : <span className="tabular-nums">{d.text}</span>;
}

export type RowActions = {
  onPreview: (item: QueueItem) => void;
  onReject: (item: QueueItem) => void;
  onApproveOne: (item: QueueItem) => void;
};

const small = "whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-50";

/** 메일 한 줄: 체크 · 유형 · 메일·대상 · 승인 방식 · 검사 · 요청자 · 기한 · 미리보기 · 승인/반려 */
export function MailRow({
  item, asOf, perm, checked, onCheck, actions, showEvent,
}: {
  item: QueueItem; asOf: string; perm: KindPermission; checked?: boolean;
  onCheck?: (v: boolean) => void; actions: RowActions; showEvent?: boolean;
}) {
  // 영업 진행 중 보류는 본부장(대리 아님)만 한 통씩 풀 수 있다
  const canAct = item.sales_hold ? perm.individual && !perm.delegated : item.individual ? perm.individual : perm.batch;
  const approveLabel = item.sales_hold ? "영업 중이지만 보내기" : perm.delegated ? "대리 승인" : "승인";
  return (
    <tr className="border-b border-ds-line align-top last:border-0">
      <td className="w-9 py-3 pl-4">
        {/* 한 통씩 확인할 메일은 묶어서 고를 수 없다 (FR-113·114) */}
        <input type="checkbox" className="size-4 accent-ds-brand-500" checked={!!checked}
          disabled={item.individual || !onCheck} onChange={(e) => onCheck?.(e.target.checked)}
          aria-label={`${item.subject} 선택`} />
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
      <td className="py-3 pr-3 whitespace-nowrap text-ds-muted">{item.requested_by}</td>
      <td className="py-3 pr-3 whitespace-nowrap"><DueChip item={item} asOf={asOf} /></td>
      <td className="py-3 pr-3">
        <button type="button" className={`${small} text-ds-brand-600`} onClick={() => actions.onPreview(item)}>미리보기</button>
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

export function MailTable({ children }: { children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-ds-line text-left text-xs text-ds-muted">
            {HEAD.map((h, i) => <th key={i} className={`py-2.5 pr-3 font-medium whitespace-nowrap ${i === 0 ? "pl-4" : ""}`}>{h}</th>)}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

/** 행사 + 메일 종류 묶음 한 줄 → 펼치면 한 통씩 (FR-111·112). 체크를 풀면 이번 묶음에서 빠진다. */
export function GroupBlock({
  group, items, asOf, perm, excluded, onToggle, onApproveGroup, actions,
}: {
  group: QueueGroup; items: QueueItem[]; asOf: string; perm: KindPermission; excluded: Set<number>;
  onToggle: (id: number, keep: boolean) => void; onApproveGroup: () => void; actions: RowActions;
}) {
  const [open, setOpen] = useState(false);
  const batch = items.filter((i) => !i.individual);
  const picked = batch.filter((i) => !excluded.has(i.draft_id)).length;
  const late = items.some((i) => dueLabel(i, asOf)?.late);
  const method = group.kind === "thank_you" ? "공통" : "일괄";
  const issueDates = new Set(items.map((i) => i.issue_date).filter(Boolean));
  const issueDate = ["regular", "newsletter"].includes(group.kind) && issueDates.size === 1 ? [...issueDates][0]! : undefined;
  return (
    <div className="rounded-xl border border-ds-line bg-ds-surface">
      <div className="flex flex-wrap items-center gap-2.5 px-4 py-3.5">
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="flex items-center gap-2 text-left"
          aria-label={`${group.event_name ?? "정기"} ${group.kind_label} ${group.count}통 ${open ? "접기" : "펼치기"}`}>
          <span aria-hidden className="inline-block w-3 text-ds-muted">{open ? "▾" : "▸"}</span>
          <span className="font-medium text-ds-strong">{group.event_name ?? "정기"}</span>
          <span className="text-ds-muted">· {group.kind_label} · {group.count}통</span>
        </button>
        <Chip tone={METHOD_TONE[method]}>{method} {batch.length}</Chip>
        {group.individual > 0 && <Chip tone="warn">개별 {group.individual}</Chip>}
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
      {open && (
        <div className="border-t border-ds-line">
          <MailTable>
            {/* 묶음으로 승인할 메일을 위에, 한 통씩 확인할 메일을 아래에 */}
            {[...batch, ...items.filter((i) => i.individual)].map((it) => (
              <MailRow key={it.draft_id} item={it} asOf={asOf} perm={perm} actions={actions}
                checked={!it.individual && !excluded.has(it.draft_id)}
                onCheck={it.individual || !perm.batch ? undefined : (v) => onToggle(it.draft_id, v)} />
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
