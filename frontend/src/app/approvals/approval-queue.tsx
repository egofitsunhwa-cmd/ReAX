"use client";

// H-08 승인 큐 (FR-109~120). 요청된 메일을 행사·종류 묶음과 한 통씩으로 나눠 보여 주고 승인·반려한다.
// 승인은 본부장. 운영 매니저는 평소 보기만 하고(내 요청 현황), 본부장이 맡긴 기간·종류에만 대리 승인한다.
// 데이터는 서버(page.tsx → data.ts)가 읽고, 바꾼 뒤에는 router.refresh() 로 다시 읽는다.
//
// 고르기 규칙
// - 묶음 메일: 처음에는 아무것도 골라져 있지 않다. 체크하거나 '전체 선택'으로 고른 메일만 승인한다.
// - 한 통씩 확인할 메일(FR-113·114): 미리보기로 한 통씩 본 메일만 고를 수 있다. 승인할 때는 한 통씩 따로 승인 요청을
//   보내서 백엔드의 '한 통씩' 규칙을 그대로 지킨다. 영업 보류 메일은 고를 수 없고 '영업 중이지만 보내기'로만.
import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";

import { approveDrafts, approveGroup, excludeUnsendable, previewGroup, requestAgain } from "./actions";
import type { QueueData } from "./data";
import { DelegationPanel } from "./delegation-panel";
import { ApproveDialog, PreviewDialog, RejectDialog } from "./dialogs";
import { UnsendableList } from "./unsendable";
import { ACTION_LABEL, groupLogs, recipientLine, shortTime } from "./format";
import { type AllState, GroupBlock, MailRow, MailTable, type RowActions } from "./queue-rows";
import { inTab, type Tab, TABS } from "./tabs";
import type { GroupPreview, KindPermission, MailKind, Problem, QueueGroup, QueueItem } from "./types";

const groupKey = (g: { event_id: string | null; kind: MailKind }) => `${g.event_id ?? "-"}|${g.kind}`;

type Pending =
  | { mode: "group"; group: QueueGroup; exclude: number[]; preview: GroupPreview }
  | { mode: "selected"; batch: number[]; single: number[] }
  | { mode: "one"; item: QueueItem };

/** 한 통씩 메일을 고를 수 있는지: 승인 권한 + 영업 보류 아님 + 미리보기로 봤음. 못 고르면 이유. */
function singleSelect(item: QueueItem, perm: KindPermission, seen: boolean): { ok: boolean; hint?: string } | null {
  if (!perm.individual) return null;
  if (item.sales_hold) return { ok: false, hint: "영업팀에 넘어간 고객 메일은 '영업 중이지만 보내기'로 한 통씩만 승인합니다" };
  if (!seen) return { ok: false, hint: "미리보기로 확인한 뒤 고를 수 있습니다" };
  return { ok: true };
}

const allState = (n: number, of: number): AllState => (n === 0 ? "none" : n === of ? "all" : "some");

export function ApprovalQueue({ data, initialTab = "all", initialMine = false }: {
  data: QueueData; initialTab?: Tab; initialMine?: boolean;
}) {
  const { queue, perms, logs, now } = data;
  const router = useRouter();
  const [refreshing, startRefresh] = useTransition();
  const [tab, setTab] = useState<Tab>(initialTab);
  const [mine, setMine] = useState(initialMine && perms.role === "ops");
  // 묶음마다 고른 메일. 처음에는 비어 있다(아무것도 미리 고르지 않음).
  const [chosen, setChosen] = useState<Map<string, Set<number>>>(new Map());
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [seen, setSeen] = useState<Set<number>>(new Set());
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
  const isMine = (it: { requested_by: string }) => it.requested_by === perms.actor;

  const view = useMemo(() => {
    const pool = mine ? queue.items.filter(isMine) : queue.items;
    const groups = queue.groups
      .filter((g) => g.batch > 0 && inTab(tab, g.kind))
      .map((g) => ({ group: g, items: pool.filter((i) => groupKey(i) === groupKey(g)) }))
      .filter((x) => x.items.some((i) => !i.individual));
    // 한 통씩 확인: 기한이 급한 것부터 (예정 시각 → 요청 시각)
    const singles = pool.filter((i) => i.individual && inTab(tab, i.kind)).sort((a, b) =>
      (a.scheduled_send_at ?? "9").localeCompare(b.scheduled_send_at ?? "9") || a.requested_at.localeCompare(b.requested_at));
    const counts = Object.fromEntries(TABS.map((t) => [t.key, t.key === "rejected"
      ? (mine ? queue.rejected.filter(isMine) : queue.rejected).length
      : pool.filter((i) => inTab(t.key, i.kind)).length])) as Record<Tab, number>;
    return { groups, singles, counts };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queue, tab, mine]);

  // 지금 화면에서 골라진 메일
  const batchOf = (items: QueueItem[]) => items.filter((i) => !i.individual);
  const excludedOf = (group: QueueGroup, items: QueueItem[]) =>
    new Set(batchOf(items).filter((i) => !chosen.get(groupKey(group))?.has(i.draft_id)).map((i) => i.draft_id));
  const batchIds = view.groups.flatMap(({ group, items }) => perms.kinds[group.kind].batch
    ? batchOf(items).filter((i) => chosen.get(groupKey(group))?.has(i.draft_id)).map((i) => i.draft_id)
    : []);
  const selectable = view.singles.filter((i) => singleSelect(i, perms.kinds[i.kind], seen.has(i.draft_id))?.ok);
  const singleIds = view.singles.filter((i) => picked.has(i.draft_id)).map((i) => i.draft_id);
  const selectedCount = batchIds.length + singleIds.length;
  const anyDelegated = Object.values(perms.kinds).some((k) => k.delegated);
  const canApproveAny = Object.values(perms.kinds).some((k) => k.batch || k.individual);
  const seenSingles = view.singles.filter((i) => seen.has(i.draft_id)).length;

  function toggle(group: QueueGroup, id: number, keep: boolean) {
    setChosen((prev) => {
      const next = new Map(prev);
      const set = new Set(next.get(groupKey(group)) ?? []);
      if (keep) set.add(id); else set.delete(id);
      next.set(groupKey(group), set);
      return next;
    });
  }
  function toggleGroup(group: QueueGroup, items: QueueItem[], keep: boolean) {
    setChosen((prev) => new Map(prev).set(groupKey(group), keep ? new Set(batchOf(items).map((i) => i.draft_id)) : new Set()));
  }
  function pick(id: number, on: boolean) {
    setPicked((prev) => { const n = new Set(prev); if (on) n.add(id); else n.delete(id); return n; });
  }
  function clearSelection() {
    setPicked(new Set());
    setChosen(new Map());
  }
  function openPreview(item: QueueItem) {
    setPreviewing(item);
    setSeen((prev) => new Set(prev).add(item.draft_id));
  }

  async function openGroup(group: QueueGroup, items: QueueItem[]) {
    setProblems([]);
    const exclude = [...excludedOf(group, items)];
    const r = await previewGroup(group.event_id, group.kind, exclude);
    if (r.ok) setPending({ mode: "group", group, exclude, preview: r.data });
    else setMsg({ tone: "error", text: r.message });
  }

  async function confirm() {
    if (!pending) return;
    setBusy(true); setProblems([]);
    let approved = 0;
    let failed: { message: string; problems?: Problem[] } | null = null;
    if (pending.mode === "group") {
      const r = await approveGroup(pending.group.event_id, pending.group.kind, pending.exclude);
      if (r.ok) approved = r.data.approved; else failed = r;
    } else if (pending.mode === "one") {
      const r = await approveDrafts([pending.item.draft_id]);
      if (r.ok) approved = r.data.approved; else failed = r;
    } else {
      // 묶음 메일은 한 번에(하나라도 안 되면 하나도 승인 안 함), 한 통씩 메일은 한 통씩 따로
      if (pending.batch.length) {
        const r = await approveDrafts(pending.batch);
        if (r.ok) approved += r.data.approved; else failed = r;
      }
      const singleProblems: Problem[] = [];
      for (const id of failed ? [] : pending.single) {
        const r = await approveDrafts([id]);
        if (r.ok) approved += r.data.approved;
        else singleProblems.push(...(r.problems ?? [{ draft_id: id, reason: r.message }]));
      }
      if (singleProblems.length) failed = { message: `${singleProblems.length}통은 승인하지 못했습니다`, problems: singleProblems };
    }
    setBusy(false);
    if (approved) {
      setPicked(new Set()); setChosen(new Map());
      refresh();
    }
    if (!failed) {
      setPending(null);
      setMsg({ tone: "ok", text: `${approved}통을 승인했습니다. 발송 대기로 넘어갔고, 발송 일정 화면에서 가상 발송합니다.` });
    } else if (failed.problems?.length) {
      setProblems(failed.problems);
      if (approved) setMsg({ tone: "ok", text: `${approved}통은 승인했습니다. 승인하지 못한 메일은 이유를 확인해 주십시오.` });
    } else {
      setPending(null);
      setMsg({ tone: "error", text: failed.message });
    }
  }

  async function cleanUp(ids: number[]) {
    const r = await excludeUnsendable(ids);
    setMsg(r.ok
      ? { tone: "ok", text: `보낼 수 없는 메일 ${r.data.excluded}통을 발송 제외로 정리했습니다. 승인 이력에 남습니다.` }
      : { tone: "error", text: r.message });
    refresh();
  }

  async function reRequest(id: number) {
    const r = await requestAgain(id);
    setMsg(r.ok && r.data.requested
      ? { tone: "ok", text: "다시 승인 요청했습니다." }
      : { tone: "error", text: r.ok ? r.data.results[0]?.message ?? "요청하지 못했습니다" : r.message });
    refresh();
  }

  const actions: RowActions = {
    onPreview: openPreview,
    onReject: setRejecting,
    onApproveOne: (item) => { setProblems([]); setPending({ mode: "one", item }); },
  };

  const dialog = !pending ? null
    : pending.mode === "group"
      ? { title: pending.preview.label, count: pending.preview.will_approve, delegated: perms.kinds[pending.group.kind].delegated, preview: pending.preview }
      : pending.mode === "one"
        ? { title: pending.item.sales_hold ? "영업 중이지만 보내기" : `${pending.item.kind_label} 한 통 승인`, count: 1, delegated: perms.kinds[pending.item.kind].delegated, preview: null }
        : {
          title: `고른 메일 ${pending.batch.length + pending.single.length}통 승인`
            + (pending.single.length ? ` (한 통씩 확인한 ${pending.single.length}통 포함)` : ""),
          count: pending.batch.length + pending.single.length, delegated: anyDelegated, preview: null,
        };

  // 운영 매니저: 내가 요청한 메일 현황
  const myPending = queue.items.filter(isMine).length;
  const myRejected = queue.rejected.filter(isMine);
  const myFixed = myRejected.filter((r) => r.fixed).length;

  const s = queue.summary;
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-[22px] font-bold text-ds-strong">승인 현황</h1>
          <p className="text-sm text-ds-muted">승인 요청된 메일을 확인하고 승인하거나 반려합니다. 승인하면 발송 대기가 됩니다.</p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Chip tone="brand">승인 대기 {s.total}</Chip>
          <Chip tone="warn">한 통씩 {s.individual}</Chip>
          {s.delayed > 0 && <Chip tone="danger">지연 {s.delayed}</Chip>}
          {s.needs_re_request > 0 && <Chip tone="warn">다시 요청 필요 {s.needs_re_request}</Chip>}
          {(queue.unsendable?.length ?? 0) > 0 && <Chip tone="danger">보낼 수 없음 {queue.unsendable?.length}</Chip>}
          <button type="button" className={button.text} onClick={refresh} disabled={refreshing}>
            {refreshing ? "불러오는 중…" : "새로고침"}
          </button>
        </div>
      </header>

      {/* 가상 발송 안내 (FR-119 · NFR-013) */}
      <p className="flex items-center gap-2.5 rounded-[10px] bg-ds-info-50 px-3.5 py-3 text-sm text-ds-info-500">
        <Chip tone="info">가상 발송</Chip>
        승인 전에는 어떤 메일도 발송 대기열에 들어가지 않습니다. 지금은 실제 메일을 보내지 않고 화면에서만 발송 처리합니다.
      </p>

      {/* 운영 매니저: 내 요청 현황 + 대리 승인 기간 (FR-109·117·118, FR-115·116) */}
      {perms.role === "ops" && (
        <div className="flex flex-col gap-2 rounded-[10px] border border-ds-line bg-ds-surface px-4 py-3.5 text-sm">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <span className="font-bold text-ds-strong">내가 요청한 메일</span>
            <span>승인 대기 <b className="tabular-nums">{myPending}</b>통</span>
            <button type="button" className={`${myRejected.length ? "text-ds-danger-500" : "text-ds-muted"} font-medium`}
              disabled={!myRejected.length} onClick={() => setTab("rejected")}>
              반려 <b className="tabular-nums">{myRejected.length}</b>통{myRejected.length ? " 보기 →" : ""}
            </button>
            {myFixed > 0 && <Chip tone="warn">고쳐서 다시 요청할 수 있음 {myFixed}</Chip>}
            <label className="ml-auto flex items-center gap-1.5 text-ds-muted">
              <input type="checkbox" className="size-4 accent-ds-brand-500" checked={mine} onChange={(e) => setMine(e.target.checked)} />
              내 요청만 보기
            </label>
          </div>
          {perms.active_delegations.length ? (
            <div className="rounded-lg bg-ds-warn-50 px-3 py-2 text-ds-warn-600">
              {perms.active_delegations.map((d) => (
                <p key={d.id}>
                  본부장이 승인을 맡긴 기간 ({d.start_date.slice(5).replace("-", ".")} ~ {d.end_date.slice(5).replace("-", ".")})
                  · <b>{d.kind_labels.join(", ")}</b> 대리 승인 가능 · {d.include_individual ? "한 통씩 메일 포함" : "한 통씩 메일은 본부장"}
                </p>
              ))}
              <p className="text-xs">대리 승인은 기록에 &lsquo;본부장 대신 승인&rsquo;으로 남습니다.</p>
            </div>
          ) : (
            <p className="text-xs text-ds-muted">승인은 본부장이 합니다. 본부장이 반려하면 상단 알림에 뜹니다.</p>
          )}
        </div>
      )}
      {/* 승인 맡기기 설정 (FR-115·116) — 본부장만 */}
      {perms.role === "head" && (
        <DelegationPanel delegations={data.delegations} delegates={data.delegates} asOf={queue.as_of}
          onChanged={(text) => { setMsg({ tone: "ok", text }); refresh(); }} />
      )}

      {msg && (
        <div role={msg.tone === "error" ? "alert" : "status"}
          className={`flex items-center justify-between rounded-[10px] px-3.5 py-3 text-sm ${msg.tone === "error" ? "bg-ds-danger-50 text-ds-danger-500" : "bg-teal-50 text-teal-700"}`}>
          {msg.text}
          <button type="button" className="text-xs" onClick={() => setMsg(null)}>닫기</button>
        </div>
      )}

      {/* ② 메일 종류별 탭 */}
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
        {tab !== "rejected" && canApproveAny && (
          <div className="mb-1.5 flex items-center gap-2">
            {selectedCount > 0 && (
              <button type="button" className={button.text} onClick={clearSelection}>선택 해제</button>
            )}
            <button type="button" className={button.primary} disabled={selectedCount === 0}
              onClick={() => { setProblems([]); setPending({ mode: "selected", batch: batchIds, single: singleIds }); }}>
              고른 {selectedCount}통 {anyDelegated ? "대리 승인" : "승인"}
            </button>
          </div>
        )}
      </div>

      {/* ③ 목록 */}
      {tab === "rejected" ? (
        <RejectedList items={mine ? myRejected : queue.rejected} onReRequest={reRequest} onPreview={openPreview} />
      ) : (
        <>
          {view.groups.length > 0 && (
            <section className="flex flex-col gap-2">
              <h2 className="text-sm font-bold text-ds-strong">행사별 묶음</h2>
              {view.groups.map(({ group, items }) => (
                <GroupBlock key={groupKey(group)} group={group} items={items} asOf={queue.as_of} now={now}
                  perm={perms.kinds[group.kind]} excluded={excludedOf(group, items)}
                  onToggle={(id, keep) => toggle(group, id, keep)} onToggleAll={(keep) => toggleGroup(group, items, keep)}
                  onApproveGroup={() => openGroup(group, items)} actions={actions} />
              ))}
            </section>
          )}
          {view.singles.length > 0 && (
            <section className="flex flex-col gap-2">
              <h2 className="flex flex-wrap items-baseline gap-x-2 text-sm font-bold text-ds-strong">
                한 통씩 확인 <span className="font-normal text-ds-muted">대표·임원 · 연락 희망 · 답변 메일 · 검사 경고 · 영업팀에 넘어감</span>
                {Object.values(perms.kinds).some((k) => k.individual) && (
                  <span className="ml-auto text-xs font-normal text-ds-muted">
                    미리보기로 확인한 메일은 골라서 한 번에 승인할 수 있습니다 · 확인 {seenSingles}/{view.singles.length}
                  </span>
                )}
              </h2>
              <div className="rounded-xl border border-ds-line bg-ds-surface">
                <MailTable selectAll={Object.values(perms.kinds).some((k) => k.individual) ? {
                  state: allState(singleIds.length, selectable.length), disabled: !selectable.length,
                  label: "확인한 메일 전체 선택",
                  onChange: (on) => setPicked(on ? new Set(selectable.map((i) => i.draft_id)) : new Set()),
                } : undefined}>
                  {view.singles.map((it) => {
                    const sel = singleSelect(it, perms.kinds[it.kind], seen.has(it.draft_id));
                    return (
                      <MailRow key={it.draft_id} item={it} asOf={queue.as_of} now={now} perm={perms.kinds[it.kind]}
                        actions={actions} showEvent seen={seen.has(it.draft_id)}
                        select={sel ? { checked: picked.has(it.draft_id), hint: sel.hint, onCheck: sel.ok ? (v) => pick(it.draft_id, v) : undefined } : undefined} />
                    );
                  })}
                </MailTable>
              </div>
            </section>
          )}
          {tab === "all" && !mine && (queue.unsendable?.length ?? 0) > 0 && (
            <UnsendableList items={queue.unsendable ?? []} onPreview={openPreview} onCleanUp={cleanUp} />
          )}
          {!view.groups.length && !view.singles.length && (
            <p className="rounded-xl border border-ds-line bg-ds-surface p-6 text-center text-sm text-ds-muted">
              {mine ? "내가 요청한 메일 중 승인 대기인 메일이 없습니다." : "승인 대기 중인 메일이 없습니다."}
            </p>
          )}
        </>
      )}

      {/* ④ 승인 이력 (FR-120): 같은 때 같은 사람이 같은 일을 한 것은 한 줄로 묶는다 */}
      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-bold text-ds-strong">최근 승인 이력</h2>
        <div className="rounded-xl border border-ds-line bg-ds-surface">
          {logs.length === 0 ? (
            <p className="p-4 text-sm text-ds-muted">아직 기록이 없습니다.</p>
          ) : (
            <ul className="divide-y divide-ds-line text-sm">
              {groupLogs(logs).slice(0, 15).map(({ first: l, items }) => (
                <li key={l.id} className="px-4 py-2.5">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="w-24 text-ds-muted tabular-nums">{shortTime(l.created_at)}</span>
                    <Chip tone={l.action === "reject" || l.action === "send_blocked" ? "danger" : l.action === "approve" ? "teal" : "neutral"}>
                      {ACTION_LABEL[l.action] ?? l.action}
                    </Chip>
                    <span className="min-w-0 flex-1 truncate">{l.kind_label} · {l.subject}</span>
                    {items.length > 1 && <Chip tone="brand">{items.length}통</Chip>}
                    <span className="text-ds-muted">{l.actor_name ?? l.actor}</span>
                  </div>
                  {l.note && <p className="pl-27 text-xs text-ds-muted">{l.note}</p>}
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
          onDone={() => { setRejecting(null); setMsg({ tone: "ok", text: "반려했습니다. 요청한 매니저에게 알림이 가고, 고친 뒤 다시 요청하면 승인 대기로 돌아옵니다." }); refresh(); }} />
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
    return <p className="rounded-xl border border-ds-line bg-ds-surface p-6 text-center text-sm text-ds-muted">반려된 메일이 없습니다.</p>;
  }
  return (
    <ul className="divide-y divide-ds-line rounded-xl border border-ds-line bg-ds-surface text-sm">
      {items.map((r) => (
        <li key={r.draft_id} className="flex flex-wrap items-start gap-3 px-4 py-3">
          <div className="min-w-0 flex-1">
            <p className="font-medium text-ds-strong">{r.kind_label} · {r.subject}</p>
            <p className="text-xs text-ds-muted">{recipientLine(r)}{r.event_name ? ` · ${r.event_name}` : ""}</p>
            <p className="mt-1 text-xs text-ds-danger-500">
              반려 이유: {r.reason ?? "-"} ({r.rejected_by}{r.rejected_at ? ` · ${shortTime(r.rejected_at)}` : ""})
            </p>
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
