"use client";

// H-09 발송 일정 (FR-121·122·123·125). ① 주간 달력 ② 가상 발송 시뮬레이션 ③ 발송 상태 ④ 기한 알림.
// 데이터는 서버(page.tsx → data.ts)가 읽고, 바꾼 뒤에는 router.refresh() 로 다시 읽는다.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";

import { Chip, type ChipTone } from "@/components/chip";
import { button } from "@/components/ds";

import { Modal } from "../approvals/dialogs";
import { cancelApproval, fetchItems, runAlerts, runSimulation } from "./actions";
import type { SendingData } from "./data";
import type { AlertMail, CalendarDay, CalendarGroup, SendItem, SendState, SimulateResult } from "./types";

const STATE_TONE: Record<SendState, ChipTone> = {
  "답변 필요": "warn", 초안: "neutral", "승인 대기": "warn", 반려: "danger", "발송 대기": "brand",
  "가상 발송 완료": "teal", 보류: "danger", 제외: "neutral",
};
const chipTone = (c: string): ChipTone => (c === "D-1" || c === "오늘" ? "warn" : "danger");
const OUTCOME_TONE: Record<string, ChipTone> = { 승인됨: "teal", 반려됨: "danger", "아직 대기": "warn", 보냄: "brand" };

const md = (iso: string) => `${iso.slice(5, 7)}.${iso.slice(8, 10)}`;
const hm = (iso: string | null) => (iso ? iso.slice(11, 16) : "-");
const shiftWeek = (start: string, weeks: number) => {
  const d = new Date(`${start}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + weeks * 7);
  return d.toISOString().slice(0, 10);
};

type Sel = { day: string; group: CalendarGroup };

export function SendingBoard({ data }: { data: SendingData }) {
  const { calendar, alerts, role } = data;
  const router = useRouter();
  const [refreshing, startRefresh] = useTransition();
  const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [blocked, setBlocked] = useState<SimulateResult["blocked"]>([]);
  const firstSel = (() => {
    const days = [...calendar.days].sort((a, b) => Number(b.is_today) - Number(a.is_today));
    const d = days.find((x) => x.groups.length);
    return d ? { day: d.date, group: d.groups[0] } : null;
  })();
  const [sel, setSel] = useState<Sel | null>(firstSel);
  const refresh = () => startRefresh(() => router.refresh());
  const canRun = role !== "sales";
  const thisWeek = (() => {
    const d = new Date(`${calendar.as_of}T00:00:00Z`);
    d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
    return d.toISOString().slice(0, 10);
  })();

  async function simulate() {
    setBusy(true);
    const r = await runSimulation();
    setBusy(false);
    if (!r.ok) { setMsg({ tone: "error", text: r.message }); return; }
    setBlocked(r.data.blocked);
    setMsg({ tone: "ok", text: `가상 발송 ${r.data.sent}통 · 예정 시각 전 ${r.data.not_due}통 · 승인 안 됨 ${r.data.not_approved}통 · 막힘 ${r.data.blocked.length}통 (실제 메일은 보내지 않았습니다)` });
    refresh();
  }

  async function checkAlerts() {
    setBusy(true);
    const r = await runAlerts();
    setBusy(false);
    setMsg(r.ok ? { tone: "ok", text: r.data.created ? `새 알림 ${r.data.created}건을 본부장·운영 매니저에게 보냈습니다 (가상)` : "새로 보낼 알림이 없습니다" }
      : { tone: "error", text: r.message });
    refresh();
  }

  const sim = calendar.simulation;
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-[22px] font-bold text-ds-strong">발송 일정</h1>
          <p className="text-sm text-ds-muted">승인된 메일이 언제 나가는지 보고, 가상 발송을 실행합니다. 기준일 {md(calendar.as_of)}</p>
        </div>
        <div className="flex items-center gap-1">
          <Link className={button.secondary} href={`/sending?start=${shiftWeek(calendar.start, -1)}`}>◀ 지난 주</Link>
          <Link className={button.secondary} href={`/sending?start=${thisWeek}`}>이번 주</Link>
          <Link className={button.secondary} href={`/sending?start=${shiftWeek(calendar.start, 1)}`}>다음 주 ▶</Link>
        </div>
      </header>

      {/* 가상 발송 안내 (FR-119 · NFR-013) */}
      <p className="flex items-center gap-2.5 rounded-[10px] bg-ds-info-50 px-3.5 py-3 text-sm text-ds-info-500">
        <Chip tone="info">가상 발송 모드</Chip>
        실제 메일 발송은 막혀 있습니다. 승인된 메일만 화면에서 &lsquo;보냄&rsquo;으로 처리합니다.
      </p>

      {msg && (
        <div role={msg.tone === "error" ? "alert" : "status"}
          className={`flex items-center justify-between rounded-[10px] px-3.5 py-3 text-sm ${msg.tone === "error" ? "bg-ds-danger-50 text-ds-danger-500" : "bg-teal-50 text-teal-700"}`}>
          {msg.text}
          <button type="button" className="text-xs" onClick={() => setMsg(null)}>닫기</button>
        </div>
      )}

      <div className="grid grid-cols-[1fr_320px] gap-5">
        {/* ① 주간 달력 (FR-121) */}
        <section className="flex flex-col gap-2">
          <h2 className="text-sm font-bold text-ds-strong">주간 발송 일정 <span className="font-normal text-ds-muted">{md(calendar.start)} ~ {md(calendar.days[6].date)}</span></h2>
          <div className="grid grid-cols-7 gap-2">
            {calendar.days.map((d) => <DayColumn key={d.date} day={d} sel={sel} onSelect={(g) => setSel({ day: d.date, group: g })} />)}
          </div>
        </section>

        {/* ② 가상 발송 시뮬레이션 (FR-122) */}
        <section className="flex flex-col gap-3 rounded-xl border border-ds-line bg-ds-surface p-4">
          <h2 className="text-sm font-bold text-ds-strong">가상 발송 시뮬레이션</h2>
          <dl className="grid grid-cols-3 gap-2 text-center">
            <Stat label="지금 보낼 대상" value={sim.due_approved} />
            <Stat label="가상 발송 기록" value={sim.send_logs} />
            <Stat label="실제 발송" value={sim.real_sent} />
          </dl>
          {sim.due_blocked > 0 && (
            <p className="text-xs text-ds-danger-500">예정 시각이 됐지만 보내지 못할 메일 {sim.due_blocked}통 (기한 지남·조건 변경·영업팀에 넘어감)</p>
          )}
          <p className="text-xs text-ds-muted">예정 시각이 된 <b>승인된</b> 메일만 보냅니다. 승인 안 된 메일은 기한이 지나도 보내지 않습니다. 보내기 직전에 참석·이메일·수신 동의를 다시 확인합니다.</p>
          {canRun ? (
            <button type="button" className={button.primary} disabled={busy || refreshing} onClick={simulate}>
              {busy ? "실행하는 중…" : "시뮬레이션 실행"}
            </button>
          ) : <Chip>본부장·운영 매니저만 실행</Chip>}
          {blocked.length > 0 && (
            <div className="rounded-lg bg-ds-danger-50 px-3 py-2.5 text-xs text-ds-danger-500">
              <p className="mb-1 font-medium">보내지 않은 메일 {blocked.length}통 (발송 대기로 남습니다)</p>
              <ul className="flex flex-col gap-0.5">
                {blocked.slice(0, 6).map((b) => <li key={b.draft_id}>{b.subject} — {b.reason}</li>)}
                {blocked.length > 6 && <li>외 {blocked.length - 6}통</li>}
              </ul>
            </div>
          )}
        </section>
      </div>

      {/* ③ 발송 상태 (FR-123) */}
      <StatusSection sel={sel} isHead={role === "head"} onChanged={(text) => { setMsg({ tone: "ok", text }); refresh(); }} />

      {/* ④ 기한 알림 (FR-125) */}
      <AlertsSection mails={alerts.mails} waiting={alerts.still_waiting} canRun={canRun} busy={busy} onRun={checkAlerts} />
    </>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg bg-ds-canvas px-2 py-2.5">
      <dd className="text-xl font-bold text-ds-strong tabular-nums">{value}</dd>
      <dt className="text-xs text-ds-muted">{label}</dt>
    </div>
  );
}

function DayColumn({ day, sel, onSelect }: { day: CalendarDay; sel: Sel | null; onSelect: (g: CalendarGroup) => void }) {
  return (
    <div className={`flex min-h-48 flex-col gap-1.5 rounded-xl border p-2 ${day.is_today ? "border-ds-brand-500 bg-ds-brand-50" : "border-ds-line bg-ds-surface"}`}>
      <p className={`text-xs font-medium ${day.business_day ? "text-ds-strong" : "text-ds-muted"}`}>
        {md(day.date)} ({day.weekday}){day.is_today && <span className="ml-1 text-ds-brand-600">오늘</span>}
        {!day.business_day && <span className="ml-1 text-ds-muted">휴일</span>}
      </p>
      {day.groups.map((g) => {
        const on = sel?.day === day.date && sel.group.kind === g.kind && sel.group.event_id === g.event_id && sel.group.issue_date === g.issue_date;
        const late = (g.chips["승인 지연"] ?? 0) + (g.chips["발송 지연"] ?? 0) + (g.chips["발송 막힘"] ?? 0);
        return (
          <button key={`${g.kind}-${g.event_id ?? g.issue_date}`} type="button" onClick={() => onSelect(g)} aria-pressed={on}
            className={`flex flex-col gap-1 rounded-lg border px-2 py-1.5 text-left text-xs ${on ? "border-ds-brand-500 ring-1 ring-ds-brand-500" : "border-ds-line"} bg-ds-surface`}>
            <span className="flex items-center justify-between">
              <span className="font-medium text-ds-strong tabular-nums">{g.time}</span>
              <span className="text-ds-muted">{g.count}통</span>
            </span>
            <Chip tone="violet">{g.kind_label}</Chip>
            <span className="line-clamp-2 text-ds-text">{g.title}</span>
            <span className="flex flex-wrap gap-1">
              {(g.states["발송 대기"] ?? 0) > 0 && <Chip tone="brand">대기 {g.states["발송 대기"]}</Chip>}
              {(g.states["가상 발송 완료"] ?? 0) > 0 && <Chip tone="teal">완료 {g.states["가상 발송 완료"]}</Chip>}
              {late > 0 && <Chip tone="danger">지연·막힘 {late}</Chip>}
            </span>
          </button>
        );
      })}
      {!day.groups.length && <p className="mt-2 text-center text-xs text-ds-muted">-</p>}
    </div>
  );
}

function StatusSection({ sel, isHead, onChanged }: { sel: Sel | null; isHead: boolean; onChanged: (text: string) => void }) {
  const [rows, setRows] = useState<SendItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [canceling, setCanceling] = useState<SendItem | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const key = sel ? `${sel.day}|${sel.group.kind}|${sel.group.event_id}|${sel.group.issue_date}` : "";

  useEffect(() => {
    if (!sel) return;
    let alive = true;
    fetchItems({ day: sel.day, kind: sel.group.kind, eventId: sel.group.event_id, issueDate: sel.group.issue_date })
      .then((r) => { if (!alive) return; if (r.ok) { setRows(r.data); setError(null); } else setError(r.message); });
    return () => { alive = false; };
    // key 가 바뀔 때만 다시 읽는다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  async function doCancel() {
    if (!canceling) return;
    setBusy(true);
    const r = await cancelApproval(canceling.draft_id, reason.trim());
    setBusy(false);
    if (r.ok) {
      setCanceling(null); setReason("");
      onChanged("승인을 취소했습니다. 승인 현황에서 다시 승인 대기로 보입니다.");
      if (sel) fetchItems({ day: sel.day, kind: sel.group.kind, eventId: sel.group.event_id, issueDate: sel.group.issue_date })
        .then((x) => { if (x.ok) setRows(x.data); });
    } else setError(r.message);
  }

  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-sm font-bold text-ds-strong">
        발송 상태 {sel && <span className="font-normal text-ds-muted">· {md(sel.day)} {sel.group.time} · {sel.group.kind_label} · {sel.group.title}</span>}
      </h2>
      <div className="rounded-xl border border-ds-line bg-ds-surface">
        {!sel && <p className="p-6 text-center text-sm text-ds-muted">이번 주에 예정된 메일이 없습니다.</p>}
        {sel && error && <p role="alert" className="p-4 text-sm text-ds-danger-500">{error}</p>}
        {sel && !rows && !error && <p className="p-4 text-sm text-ds-muted">불러오는 중…</p>}
        {sel && rows && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-ds-line text-left text-xs text-ds-muted">
                  {["메일 · 받는 분", "예정 시각", "상태", "지연·막힘", "승인", ""].map((h, i) =>
                    <th key={i} className={`py-2.5 pr-3 font-medium whitespace-nowrap ${i === 0 ? "pl-4" : ""}`}>{h}</th>)}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.draft_id} className="border-b border-ds-line align-top last:border-0">
                    <td className="min-w-72 py-3 pr-3 pl-4">
                      <p className="font-medium text-ds-strong">{r.subject}</p>
                      <p className="text-xs text-ds-muted">{[r.recipient.name, r.recipient.company].filter(Boolean).join(" · ") || "구독자"}</p>
                    </td>
                    <td className="py-3 pr-3 whitespace-nowrap tabular-nums">{hm(r.scheduled_send_at)}{r.sent_at && <p className="text-xs text-ds-muted">보냄 {hm(r.sent_at)}</p>}</td>
                    <td className="py-3 pr-3"><Chip tone={STATE_TONE[r.state]}>{r.state}</Chip></td>
                    <td className="py-3 pr-3"><div className="flex flex-wrap gap-1">{r.chips.map((c) => <Chip key={c} tone={chipTone(c)}>{c}</Chip>)}</div></td>
                    <td className="py-3 pr-3 text-xs whitespace-nowrap text-ds-muted">{r.approved_by ?? "-"}</td>
                    <td className="py-3 pr-4 text-right">
                      {isHead && r.state === "발송 대기" && (
                        <button type="button" className="rounded-lg border border-ds-line px-2.5 py-1 text-xs font-medium whitespace-nowrap"
                          onClick={() => setCanceling(r)}>승인 취소</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {canceling && (
        <Modal label="승인 취소" onClose={() => setCanceling(null)} footer={
          <>
            <button type="button" className={button.secondary} onClick={() => setCanceling(null)}>닫기</button>
            <button type="button" className={button.primary} disabled={busy} onClick={doCancel}>{busy ? "취소하는 중…" : "승인 취소"}</button>
          </>
        }>
          <p className="text-ds-muted">{canceling.subject}</p>
          <p>보내기 전이라 승인을 취소할 수 있습니다. 취소하면 승인 대기로 돌아갑니다 (대리 승인 포함).</p>
          <label className="flex flex-col gap-1.5">
            <span className="font-medium text-ds-strong">이유 (선택)</span>
            <textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)}
              className="w-full rounded-lg border border-ds-line bg-ds-surface px-3.5 py-2.5 text-sm text-ds-strong" />
          </label>
        </Modal>
      )}
    </section>
  );
}

function AlertsSection({ mails, waiting, canRun, busy, onRun }: {
  mails: AlertMail[]; waiting: number; canRun: boolean; busy: boolean; onRun: () => void;
}) {
  const [open, setOpen] = useState<number | null>(null);
  const [preview, setPreview] = useState<AlertMail | null>(null);
  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-ds-strong">
          기한 알림 <span className="font-normal text-ds-muted">승인 기한 하루 전 · 기한 지남 → 본부장·운영 매니저 (가상 발송) · 아직 대기 {waiting}건</span>
        </h2>
        {canRun && <button type="button" className={button.text} disabled={busy} onClick={onRun}>지금 알림 점검</button>}
      </div>
      <div className="rounded-xl border border-ds-line bg-ds-surface">
        {!mails.length ? (
          <p className="p-6 text-center text-sm text-ds-muted">
            아직 보낸 알림이 없습니다. 승인 기한 하루 전과 기한이 지난 뒤에 본부장·운영 매니저에게 알림이 갑니다.
          </p>
        ) : (
          <ul className="divide-y divide-ds-line text-sm">
            {mails.map((m) => {
              const d1 = m.items.filter((i) => i.stage === "d1").length;
              const over = m.count - d1;
              return (
                <li key={m.id}>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3">
                    <button type="button" aria-expanded={open === m.id} onClick={() => setOpen(open === m.id ? null : m.id)}
                      className="flex items-center gap-2 text-left">
                      <span aria-hidden className="inline-block w-3 text-ds-muted">{open === m.id ? "▾" : "▸"}</span>
                      <span className="text-ds-muted tabular-nums">{md(m.alert_date)} {hm(m.sent_at)}</span>
                      <span className="text-ds-strong">{m.recipients.join(" · ")}</span>
                      <span className="text-ds-muted">· {m.count}통</span>
                    </button>
                    {d1 > 0 && <Chip tone="warn">D-1 {d1}</Chip>}
                    {over > 0 && <Chip tone="danger">기한 지남 {over}</Chip>}
                    <button type="button" className={`${button.text} ml-auto`} onClick={() => setPreview(m)}>알림 메일 미리보기</button>
                  </div>
                  {open === m.id && (
                    <table className="w-full border-t border-ds-line text-sm">
                      <tbody>
                        {m.items.map((i) => (
                          <tr key={`${i.draft_id}-${i.stage}`} className="border-b border-ds-line last:border-0">
                            <td className="py-2.5 pr-3 pl-10 whitespace-nowrap">{i.kind_label}</td>
                            <td className="py-2.5 pr-3">
                              <Link href="/approvals" className="text-ds-brand-600 hover:underline">{i.subject}</Link>
                              <p className="text-xs text-ds-muted">{i.title}</p>
                            </td>
                            <td className="py-2.5 pr-3"><Chip tone={i.stage === "d1" ? "warn" : "danger"}>{i.stage_label}</Chip></td>
                            <td className="py-2.5 pr-3 text-xs whitespace-nowrap text-ds-muted">기한 {md(i.deadline_at)} {hm(i.deadline_at)}</td>
                            <td className="py-2.5 pr-4"><Chip tone={OUTCOME_TONE[i.outcome]}>{i.outcome}</Chip></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
      {preview && (
        <Modal label="알림 메일 미리보기 · 가상 발송" onClose={() => setPreview(null)}>
          <dl className="grid grid-cols-[72px_1fr] gap-x-3 gap-y-2 text-[13px]">
            <dt className="text-ds-muted">받는 사람</dt><dd>{preview.recipients.join(" · ")}</dd>
            <dt className="text-ds-muted">제목</dt><dd>{preview.subject}</dd>
          </dl>
          <pre className="max-h-[50vh] overflow-auto rounded-lg bg-ds-canvas px-4 py-3.5 leading-[1.6] whitespace-pre-wrap">{preview.body}</pre>
        </Modal>
      )}
    </section>
  );
}
