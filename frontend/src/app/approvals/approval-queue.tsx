"use client";

// H-08 승인 큐 (FR-109~120). 요청된 메일을 행사·종류 묶음과 한 통씩으로 나눠 보여 주고 승인·반려한다.
// 승인은 본부장. 운영 매니저는 평소 보기만 하고, 본부장이 맡긴 기간·종류에만 대리 승인한다.
// 데이터는 서버(page.tsx → data.ts)가 읽고, 바꾼 뒤에는 router.refresh() 로 다시 읽는다.
import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";

import { approveDrafts, approveGroup, previewGroup, requestAgain } from "./actions";
import type { QueueData } from "./data";
import { DelegationPanel } from "./delegation-panel";
import { ApproveDialog, PreviewDialog, RejectDialog } from "./dialogs";
import { ACTION_LABEL, recipientLine, shortTime } from "./format";
import { GroupBlock, MailRow, MailTable, type RowActions } from "./queue-rows";
import type { GroupPreview, MailKind, Problem, QueueGroup, QueueItem } from "./types";

type Tab = "all" | "thank_you" | "custom" | "individual" | "regular" | "rejected";
const TABS: { key: Tab; label: string }[] = [
  { key: "all", label: "전체" }, { key: "thank_you", label: "감사 메일 · 공통" }, { key: "custom", label: "맞춤 연락 · 일괄" },
  { key: "individual", label: "개별 승인" }, { key: "regular", label: "정기 콘텐츠" }, { key: "rejected", label: "반려" },
];
const groupKey = (g: { event_id: string | null; kind: MailKind }) => `${g.event_id ?? "-"}|${g.kind}`;
const inTab = (tab: Tab, kind: MailKind) =>
  tab === "all" || kind === tab || (tab === "custom" && kind === "answer") || (tab === "regular" && kind === "newsletter");

type Pending =
  | { mode: "group"; group: QueueGroup; preview: GroupPreview }
  | { mode: "selected"; ids: number[] }
  | { mode: "one"; item: QueueItem };

export function ApprovalQueue({ data }: { data: QueueData }) {
  const { queue, perms, logs } = data;
  const router = useRouter();
  const [refreshing, startRefresh] = useTransition();
  const [tab, setTab] = useState<Tab>("all");
  const [excluded, setExcluded] = useState<Map<string, Set<number>>>(new Map());
  const [pending, setPending] = useState<Pending | null>(null);
  const [problems, setProblems] = useState<Problem[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [rejecting, setRejecting] = useState<QueueItem | null>(null);
  const [previewing, setPreviewing] = useState<QueueItem | null>(null);

  const refresh = () => startRefresh(() => router.refresh());
  const subjectOf = (id: number) => {
    const it = queue.items.find((x) => x.draft_id === id);
    return it ? `${it.subject} (${recipientLine(it)})` : `#${id}`;
  };

  const view = useMemo(() => {
    const items = queue.items.filter((it) => (tab === "individual" ? it.individual : inTab(tab, it.kind)));
    const groups = tab === "individual" ? [] : queue.groups
      .filter((g) => g.batch > 0 && inTab(tab, g.kind))
      .map((g) => ({ group: g, items: queue.items.filter((i) => groupKey(i) === groupKey(g)) }))
      .filter((x) => x.items.some((i) => !i.individual));
    const counts: Record<Tab, number> = {
      all: queue.items.length,
      thank_you: queue.items.filter((i) => i.kind === "thank_you").length,
      custom: queue.items.filter((i) => i.kind === "custom" || i.kind === "answer").length,
      individual: queue.items.filter((i) => i.individual).length,
      regular: queue.items.filter((i) => i.kind === "regular" || i.kind === "newsletter").length,
      rejected: queue.rejected.length,
    };
    return { groups, singles: items.filter((i) => i.individual), counts };
  }, [queue, tab]);

  const selectedIds = view.groups.flatMap(({ group, items }) => perms.kinds[group.kind].batch
    ? items.filter((i) => !i.individual && !excluded.get(groupKey(group))?.has(i.draft_id)).map((i) => i.draft_id)
    : []);
  const anyDelegated = Object.values(perms.kinds).some((k) => k.delegated);

  function toggle(group: QueueGroup, id: number, keep: boolean) {
    setExcluded((prev) => {
      const next = new Map(prev);
      const set = new Set(next.get(groupKey(group)) ?? []);
      if (keep) set.delete(id); else set.add(id);
      next.set(groupKey(group), set);
      return next;
    });
  }

  async function openGroup(group: QueueGroup) {
    setProblems([]);
    const r = await previewGroup(group.event_id, group.kind, [...(excluded.get(groupKey(group)) ?? [])]);
    if (r.ok) setPending({ mode: "group", group, preview: r.data });
    else setMsg({ tone: "error", text: r.message });
  }

  async function confirm() {
    if (!pending) return;
    setBusy(true); setProblems([]);
    const r = pending.mode === "group"
      ? await approveGroup(pending.group.event_id, pending.group.kind, [...(excluded.get(groupKey(pending.group)) ?? [])])
      : await approveDrafts(pending.mode === "one" ? [pending.item.draft_id] : pending.ids);
    setBusy(false);
    if (r.ok) {
      setPending(null); setExcluded(new Map());
      setMsg({ tone: "ok", text: `${r.data.approved}통을 승인했어요. 발송 대기로 넘어갔고, 발송 일정 화면에서 가상 발송해요.` });
      refresh();
    } else if (r.problems?.length) {
      setProblems(r.problems);
    } else {
      setPending(null);
      setMsg({ tone: "error", text: r.message });
    }
  }

  async function reRequest(id: number) {
    const r = await requestAgain(id);
    setMsg(r.ok && r.data.requested
      ? { tone: "ok", text: "다시 승인 요청했어요." }
      : { tone: "error", text: r.ok ? r.data.results[0]?.message ?? "요청하지 못했어요" : r.message });
    refresh();
  }

  const actions: RowActions = {
    onPreview: setPreviewing,
    onReject: setRejecting,
    onApproveOne: (item) => { setProblems([]); setPending({ mode: "one", item }); },
  };

  const dialog = !pending ? null
    : pending.mode === "group"
      ? { title: pending.preview.label, count: pending.preview.will_approve, delegated: perms.kinds[pending.group.kind].delegated, preview: pending.preview }
      : pending.mode === "one"
        ? { title: pending.item.sales_hold ? "영업 중이지만 보내기" : `${pending.item.kind_label} 한 통 승인`, count: 1, delegated: perms.kinds[pending.item.kind].delegated, preview: null }
        : { title: `선택한 메일 ${pending.ids.length}통 승인`, count: pending.ids.length, delegated: anyDelegated, preview: null };

  const s = queue.summary;
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-[22px] font-bold text-ds-strong">승인 현황</h1>
          <p className="text-sm text-ds-muted">승인 요청된 메일을 확인하고 승인하거나 반려해요. 승인하면 발송 대기가 돼요.</p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Chip tone="brand">승인 대기 {s.total}</Chip>
          <Chip tone="warn">한 통씩 {s.individual}</Chip>
          {s.delayed > 0 && <Chip tone="danger">지연 {s.delayed}</Chip>}
          {s.needs_re_request > 0 && <Chip tone="warn">다시 요청 필요 {s.needs_re_request}</Chip>}
          <button type="button" className={button.text} onClick={refresh} disabled={refreshing}>
            {refreshing ? "불러오는 중…" : "새로고침"}
          </button>
        </div>
      </header>

      {/* 가상 발송 안내 (FR-119 · NFR-013) */}
      <p className="flex items-center gap-2.5 rounded-[10px] bg-ds-info-50 px-3.5 py-3 text-sm text-ds-info-500">
        <Chip tone="info">가상 발송</Chip>
        승인 전에는 어떤 메일도 발송 대기열에 들어가지 않아요. 지금은 실제 메일을 보내지 않고 화면에서만 발송 처리해요.
      </p>

      {/* 승인 권한 배너 (FR-115·116) */}
      {perms.role === "ops" && (perms.active_delegations.length ? (
        <div className="flex flex-col gap-0.5 rounded-[10px] bg-ds-warn-50 px-3.5 py-3 text-sm text-ds-warn-600">
          {perms.active_delegations.map((d) => (
            <p key={d.id}>
              본부장이 승인을 맡긴 기간 ({d.start_date.slice(5).replace("-", ".")} ~ {d.end_date.slice(5).replace("-", ".")})
              · <b>{d.kind_labels.join(", ")}</b> 대리 승인 가능 · {d.include_individual ? "한 통씩 메일 포함" : "한 통씩 메일은 본부장"}
            </p>
          ))}
          <p className="text-xs">대리 승인은 기록에 &lsquo;본부장 대신 승인&rsquo;으로 남아요.</p>
        </div>
      ) : (
        <p className="rounded-[10px] bg-ds-neutral px-3.5 py-3 text-sm text-ds-muted">
          승인은 본부장이 해요. 지금은 승인 현황을 <b>볼 수만</b> 있어요.
        </p>
      ))}
      {/* 승인 맡기기 설정 (FR-115·116) — 본부장만 */}
      {perms.role === "head" && (
        <DelegationPanel delegations={data.delegations} asOf={queue.as_of}
          onChanged={(text) => { setMsg({ tone: "ok", text }); refresh(); }} />
      )}

      {msg && (
        <div role={msg.tone === "error" ? "alert" : "status"}
          className={`flex items-center justify-between rounded-[10px] px-3.5 py-3 text-sm ${msg.tone === "error" ? "bg-ds-danger-50 text-ds-danger-500" : "bg-teal-50 text-teal-700"}`}>
          {msg.text}
          <button type="button" className="text-xs" onClick={() => setMsg(null)}>닫기</button>
        </div>
      )}

      {/* ② 유형별 탭 */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ds-line">
        <div role="tablist" className="flex items-center gap-1">
          {TABS.map((t) => {
            const on = tab === t.key;
            return (
              <button key={t.key} type="button" role="tab" aria-selected={on} onClick={() => setTab(t.key)}
                className={`-mb-px border-b-2 px-3 pt-2 pb-2.5 text-sm ${on ? "border-ds-brand-500 font-medium text-ds-strong" : "border-transparent text-ds-muted"}`}>
                {t.label} <span className="tabular-nums text-ds-muted">{view.counts[t.key]}</span>
              </button>
            );
          })}
        </div>
        {tab !== "rejected" && tab !== "individual" && selectedIds.length > 0 && (
          <button type="button" className={`${button.primary} mb-1.5`}
            onClick={() => { setProblems([]); setPending({ mode: "selected", ids: selectedIds }); }}>
            선택 {selectedIds.length}건 {anyDelegated ? "대리 승인" : "승인"}
          </button>
        )}
      </div>

      {/* ③ 목록 */}
      {tab === "rejected" ? (
        <RejectedList items={queue.rejected} onReRequest={reRequest} onPreview={setPreviewing} />
      ) : (
        <>
          {view.groups.length > 0 && (
            <section className="flex flex-col gap-2">
              <h2 className="text-sm font-bold text-ds-strong">행사별 묶음</h2>
              {view.groups.map(({ group, items }) => (
                <GroupBlock key={groupKey(group)} group={group} items={items} asOf={queue.as_of}
                  perm={perms.kinds[group.kind]} excluded={excluded.get(groupKey(group)) ?? new Set()}
                  onToggle={(id, keep) => toggle(group, id, keep)} onApproveGroup={() => openGroup(group)} actions={actions} />
              ))}
            </section>
          )}
          {view.singles.length > 0 && (
            <section className="flex flex-col gap-2">
              <h2 className="text-sm font-bold text-ds-strong">
                한 통씩 확인 <span className="font-normal text-ds-muted">대표·임원 · 연락 희망 · 답변 메일 · 검사 경고 · 영업팀에 넘어감</span>
              </h2>
              <div className="rounded-xl border border-ds-line bg-ds-surface">
                <MailTable>
                  {view.singles.map((it) => (
                    <MailRow key={it.draft_id} item={it} asOf={queue.as_of} perm={perms.kinds[it.kind]} actions={actions} showEvent />
                  ))}
                </MailTable>
              </div>
            </section>
          )}
          {!view.groups.length && !view.singles.length && (
            <p className="rounded-xl border border-ds-line bg-ds-surface p-6 text-center text-sm text-ds-muted">승인 대기 중인 메일이 없어요.</p>
          )}
        </>
      )}

      {/* ④ 승인 이력 (FR-120) */}
      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-bold text-ds-strong">최근 승인 이력</h2>
        <div className="rounded-xl border border-ds-line bg-ds-surface">
          {logs.length === 0 ? (
            <p className="p-4 text-sm text-ds-muted">아직 기록이 없어요.</p>
          ) : (
            <ul className="divide-y divide-ds-line text-sm">
              {logs.map((l) => (
                <li key={l.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5">
                  <span className="w-24 text-ds-muted tabular-nums">{shortTime(l.created_at)}</span>
                  <Chip tone={l.action === "reject" ? "danger" : l.action === "approve" ? "teal" : "neutral"}>
                    {ACTION_LABEL[l.action] ?? l.action}
                  </Chip>
                  <span className="min-w-0 flex-1 truncate">{l.kind_label} · {l.subject}</span>
                  <span className="text-ds-muted">{l.actor}</span>
                  {l.note && <span className="w-full pl-27 text-xs text-ds-muted">{l.note}</span>}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>


      {dialog && (
        <ApproveDialog title={dialog.title} count={dialog.count} delegated={dialog.delegated} preview={dialog.preview}
          problems={problems} busy={busy} subjectOf={subjectOf} onConfirm={confirm}
          onClose={() => { setPending(null); setProblems([]); }} />
      )}
      {rejecting && (
        <RejectDialog key={`reject-${rejecting.draft_id}`} item={rejecting} onClose={() => setRejecting(null)}
          onDone={() => { setRejecting(null); setMsg({ tone: "ok", text: "반려했어요. 고친 뒤 다시 요청하면 승인 대기로 돌아와요." }); refresh(); }} />
      )}
      {previewing && <PreviewDialog key={`preview-${previewing.draft_id}`} item={previewing} onClose={() => setPreviewing(null)} />}
    </>
  );
}

/** 반려 탭 (FR-117·118): 반려 이유와, 고쳤으면 다시 요청 버튼 */
function RejectedList({ items, onReRequest, onPreview }: {
  items: QueueData["queue"]["rejected"]; onReRequest: (id: number) => void; onPreview: (it: QueueItem) => void;
}) {
  if (!items.length) {
    return <p className="rounded-xl border border-ds-line bg-ds-surface p-6 text-center text-sm text-ds-muted">반려된 메일이 없어요.</p>;
  }
  return (
    <ul className="divide-y divide-ds-line rounded-xl border border-ds-line bg-ds-surface text-sm">
      {items.map((r) => (
        <li key={r.draft_id} className="flex flex-wrap items-start gap-3 px-4 py-3">
          <div className="min-w-0 flex-1">
            <p className="font-medium text-ds-strong">{r.kind_label} · {r.subject}</p>
            <p className="text-xs text-ds-muted">{recipientLine(r)}{r.event_name ? ` · ${r.event_name}` : ""}</p>
            <p className="mt-1 text-xs text-ds-danger-500">반려 이유: {r.reason ?? "-"} ({r.rejected_by})</p>
          </div>
          <button type="button" className={button.text} onClick={() => onPreview(r)}>미리보기</button>
          {r.fixed
            ? <button type="button" className={button.primary} onClick={() => onReRequest(r.draft_id)}>다시 요청</button>
            : <span className="self-center"><Chip>문안을 고친 뒤 다시 요청</Chip></span>}
        </li>
      ))}
    </ul>
  );
}
