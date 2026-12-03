"use client";

import { useRouter } from "next/navigation";
import { useId, useMemo, useState, useTransition } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";
import type { Role } from "@/lib/b/role";
import {
  ACTION_LABEL,
  EXCLUSION_REASONS,
  flatItems,
  formatValue,
  formatWhen,
  pendingChanges,
  REQUEST_STATUS,
  sameValue,
  type ChangeRequest,
  type CriteriaHistory,
  type Criterion,
  type CriterionValue,
} from "@/lib/c/criteria";

import { decideRequest, fetchCriteriaHistory, resetCriterion, saveCriteria, type SaveOutcome } from "./actions";
import type { CriteriaData } from "./data";

// Figma "O-11 연락 기준": 수신 동의 정책 · 임원 직함 범위 · 후속 규칙 요약 (+ 영업 인계 기한, 발송 제외 사유).
// 요구사항 번호는 각 영역 주석에 둔다 (화면에는 번호를 찍지 않는다).

type Draft = Record<string, CriterionValue>;
type Notice = { ok: boolean; text: string } | null;

const CONSENT_KEYS = [
  "decliner_thank_you", "decliner_materials", "decliner_survey", "decliner_answer",
  "exclude_absentees", "hold_unconfirmed_consent", "recheck_before_send",
];

const input =
  "h-10 w-full rounded-lg border border-ds-line bg-ds-surface px-3.5 text-sm text-ds-strong disabled:bg-ds-neutral disabled:text-ds-muted";

export function ContactCriteria({ data, role }: { data: CriteriaData; role: Role }) {
  const router = useRouter();
  const { page, rules, requests } = data;
  const items = useMemo(() => flatItems(page), [page]);
  const byKey = useMemo(() => Object.fromEntries(items.map((i) => [i.key, i])), [items]);
  const [draft, setDraft] = useState<Draft>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [confirm, setConfirm] = useState(false);
  const [done, setDone] = useState<SaveOutcome | null>(null);
  const [resetTarget, setResetTarget] = useState<Criterion | null>(null);
  const [history, setHistory] = useState<CriteriaHistory[] | null>(null);
  const [busy, start] = useTransition();

  const head = role === "head";
  const changes = pendingChanges(items, draft);
  const valueOf = (k: string): CriterionValue => (k in draft ? draft[k] : byKey[k].value);
  const edit = (k: string, v: CriterionValue) => setDraft((d) => ({ ...d, [k]: v }));
  const dirty = (k: string) => k in draft && !sameValue(draft[k], byKey[k].value);

  const openHistory = () =>
    start(async () => {
      const r = await fetchCriteriaHistory();
      if (r.ok) setHistory(r.data);
      else setNotice({ ok: false, text: r.message });
    });

  const save = (reason: string) =>
    start(async () => {
      const r = await saveCriteria(
        changes.map((c) => ({ key: c.item.key, label: c.item.label, value: c.value })),
        reason,
      );
      if (!r.ok) return setNotice({ ok: false, text: r.message });
      const failedKeys = new Set(r.data.failed.map((f) => f.key));
      setDraft((d) => Object.fromEntries(Object.entries(d).filter(([k]) => failedKeys.has(k))));
      setConfirm(false);
      setDone(r.data);
      router.refresh();
    });

  const reset = (reason: string) =>
    start(async () => {
      if (!resetTarget) return;
      const r = await resetCriterion(resetTarget.key, reason);
      if (!r.ok) return setNotice({ ok: false, text: r.message });
      setDraft((d) => Object.fromEntries(Object.entries(d).filter(([k]) => k !== resetTarget.key)));
      setNotice({ ok: true, text: `'${resetTarget.label}'을(를) 처음 값으로 되돌렸습니다.` });
      setResetTarget(null);
      router.refresh();
    });

  // 반려는 바로 처리하지 않고 이유를 받는 창을 먼저 띄운다
  const [rejectTarget, setRejectTarget] = useState<ChangeRequest | null>(null);
  const decide = (r: ChangeRequest, apply: boolean, note = "") =>
    start(async () => {
      const res = await decideRequest(r.id, apply, note);
      setNotice(
        res.ok
          ? { ok: true, text: apply ? `'${r.label}' 변경 요청을 적용했습니다.` : `'${r.label}' 변경 요청을 반려했습니다. 요청한 매니저에게 이유와 함께 알림이 갑니다.` }
          : { ok: false, text: res.message },
      );
      if (res.ok) {
        setRejectTarget(null);
        router.refresh();
      }
    });

  const field = (k: string) => <Field item={byKey[k]} value={valueOf(k)} dirty={dirty(k)} head={head} onChange={(v) => edit(k, v)} onReset={() => setResetTarget(byKey[k])} />;

  return (
    <>
      <div className="flex items-end justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">연락 기준</h1>
          <p className="text-[13px] text-ds-muted">
            발송 시점·횟수·수신 동의·승인 규칙 기반으로 검증하고 변경 이력이 기록됩니다
          </p>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <div className="flex gap-2">
            <button type="button" className={button.secondary} onClick={openHistory} disabled={busy}>
              변경 이력
            </button>
            <button type="button" className={button.primary} disabled={busy || changes.length === 0} onClick={() => setConfirm(true)}
              aria-describedby={changes.length === 0 ? "criteria-save-hint" : undefined}>
              {head ? "저장" : "변경 요청"}
              {changes.length > 0 && ` (${changes.length})`}
            </button>
          </div>
          {changes.length === 0 && (
            <p id="criteria-save-hint" className="text-xs text-ds-muted">
              {head ? "아래에서 값을 바꾸면 저장할 수 있습니다." : "아래에서 값을 바꾸면 변경 요청을 보낼 수 있습니다."}
            </p>
          )}
        </div>
      </div>

      {notice && (
        <p
          role={notice.ok ? "status" : "alert"}
          className={`rounded-[10px] px-3.5 py-3 text-sm ${notice.ok ? "bg-ds-brand-50 text-ds-brand-600" : "bg-ds-danger-50 text-red-700"}`}
        >
          {notice.text}
        </p>
      )}

      {head && requests && requests.pending_count > 0 && (
        <Requests requests={requests.requests} byKey={byKey} busy={busy}
          onApply={(r) => decide(r, true)} onReject={(r) => setRejectTarget(r)} />
      )}
      {!head && data.mine && data.mine.requests.length > 0 && <MyRequests requests={data.mine.requests} byKey={byKey} />}

      {/* 발송 시각·기한·업무 시간은 김선화 요구사항(FR-059·063·069·070·076)이라 이 화면에서 바꾸지 않는다. 화면 안내 문구는 사용자 결정(12-03)으로 뺐다 */}

      <div className="grid grid-cols-[2fr_1fr] gap-5">
        {/* 수신 동의 정책 FR-099~104·107·108·199 */}
        <Card title="수신 동의 정책">
          <ul className="flex flex-col">
            {CONSENT_KEYS.map((k) => (
              <Toggle key={k} item={byKey[k]} value={valueOf(k) as boolean} dirty={dirty(k)} head={head}
                onChange={(v) => edit(k, v)} onReset={() => setResetTarget(byKey[k])} />
            ))}
          </ul>
        </Card>

        <div className="flex flex-col gap-5">
          {/* 임원 직함 범위 FR-113·132 */}
          <TitlesCard item={byKey.exec_titles} value={valueOf("exec_titles") as string[]} dirty={dirty("exec_titles")}
            head={head} onChange={(v) => edit("exec_titles", v)} onReset={() => setResetTarget(byKey.exec_titles)} />
          {/* 연락 희망자 영업 인계 기한 FR-137 */}
          <Card title="영업 인계">{field("handoff_due_days")}</Card>
          {/* 후속 규칙 요약 FR-099·106 */}
          <Card title="후속 규칙 요약">
            <ul className="flex flex-col gap-1.5 text-xs text-ds-text">
              {rules.map((r) => (
                <li key={r.kind} title={`쓰는 제외 사유: ${r.reasons.join(" · ")}`}>
                  · {r.label}: {r.who}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>

      <ExclusionReasons rules={rules} />

      {confirm && (
        <ReasonDialog
          title={head ? "연락 기준 저장" : "변경 요청 보내기"}
          submit={head ? "저장" : "요청 보내기"}
          busy={busy}
          onCancel={() => setConfirm(false)}
          onSubmit={save}
          summary={changes.map((c) => `${c.item.label}: ${formatValue(c.item.type, c.item.value, c.item.key)} → ${formatValue(c.item.type, c.value, c.item.key)}`)}
        />
      )}
      {resetTarget && (
        <ReasonDialog
          title="처음 값으로 되돌리기"
          submit="되돌리기"
          busy={busy}
          onCancel={() => setResetTarget(null)}
          onSubmit={reset}
          summary={[`${resetTarget.label}: ${formatValue(resetTarget.type, resetTarget.value, resetTarget.key)} → ${formatValue(resetTarget.type, resetTarget.default, resetTarget.key)}`]}
        />
      )}
      {rejectTarget && (
        <ReasonDialog
          title="변경 요청 반려"
          label="반려 이유 (필수, 요청한 매니저에게 보입니다)"
          submit="반려"
          busy={busy}
          onCancel={() => setRejectTarget(null)}
          onSubmit={(reason) => decide(rejectTarget, false, reason)}
          summary={[
            `${rejectTarget.label}: ${requestValue(rejectTarget, byKey, "current")} → ${requestValue(rejectTarget, byKey, "proposed")}`,
            `요청: ${rejectTarget.requested_by_name ?? rejectTarget.requested_by} · ${formatWhen(rejectTarget.created_at)}`,
            `요청 이유: ${rejectTarget.reason}`,
          ]}
        />
      )}
      {done && <DoneModal outcome={done} onClose={() => setDone(null)} />}
      {history && <HistoryModal rows={history} onClose={() => setHistory(null)} />}
    </>
  );
}

/* ---------------------------------------------------------------- 카드 · 필드 */

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3 rounded-xl border border-ds-line bg-ds-surface p-5">
      <h2 className="text-base font-bold text-ds-strong">{title}</h2>
      {children}
    </section>
  );
}

type FieldProps<V> = { item: Criterion; value: V; dirty: boolean; head: boolean; onChange: (v: V) => void; onReset: () => void };

/** 바꿀 수 있는 항목이라도 아직 메일 규칙에 반영되지 않았으면(applied=false) 바꾸지 못하게 막는다 */
const preparing = (item: Criterion) => item.editable && !item.applied;
const locked = (item: Criterion) => !item.editable || !item.applied;

/** 항목 이름 옆 표시: 출처(김선화 요구사항), 고정, 준비 중 */
function Meta({ item, dirty, head, onReset }: { item: Criterion; dirty: boolean; head: boolean; onReset: () => void }) {
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {item.source && <Chip tone="info">{item.source}</Chip>}
      {!item.editable && <Chip>정책 고정</Chip>}
      {preparing(item) && <Chip title="아직 메일 규칙에 반영되지 않아 바꿀 수 없습니다">준비 중</Chip>}
      {item.pending_requests > 0 && <Chip tone="violet">변경 요청 {item.pending_requests}</Chip>}
      {dirty && <Chip tone="brand">수정됨</Chip>}
      {head && item.changed && !dirty && !preparing(item) && (
        <button type="button" className="text-xs font-medium text-ds-brand-600" onClick={onReset} aria-label={`${item.label} 처음 값으로`}>
          처음 값({formatValue(item.type, item.default, item.key)})으로
        </button>
      )}
    </span>
  );
}

function Field({ item, value, dirty, head, onChange, onReset }: FieldProps<CriterionValue>) {
  const id = useId();
  const range = item.type === "int" && item.min !== null && item.max !== null ? `${item.min}~${item.max}` : null;
  return (
    <div className={`flex flex-col gap-1 ${preparing(item) ? "opacity-50" : ""}`}>
      <label htmlFor={id} className="text-xs font-medium text-ds-muted">
        {item.label}
        {range && <span className="font-normal"> ({range})</span>}
      </label>
      {item.type === "int" ? (
        <input id={id} type="number" className={input} disabled={locked(item)} min={item.min ?? undefined} max={item.max ?? undefined}
          value={Number(value)} onChange={(e) => onChange(e.target.value === "" ? 0 : Number(e.target.value))} />
      ) : (
        <input id={id} className={input} disabled={locked(item)} value={String(value)} onChange={(e) => onChange(e.target.value)} />
      )}
      {item.note && <p className="text-[11px] text-ds-muted">{item.note}</p>}
      <Meta item={item} dirty={dirty} head={head} onReset={onReset} />
    </div>
  );
}

/** 수신 동의 정책의 켜짐/꺼짐. 정책으로 고정된 항목은 보기만 */
function Toggle({ item, value, dirty, head, onChange, onReset }: FieldProps<boolean>) {
  return (
    <li className={`flex items-center justify-between gap-4 border-b border-ds-line py-3 last:border-b-0 ${preparing(item) ? "opacity-50" : ""}`}>
      <div className="flex min-w-0 flex-col gap-1">
        <p className="text-sm font-bold text-ds-strong">{item.label}</p>
        <p className="text-xs text-ds-muted">{item.note}</p>
        <Meta item={item} dirty={dirty} head={head} onReset={onReset} />
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={value}
        aria-label={item.label}
        disabled={locked(item)}
        onClick={() => onChange(!value)}
        className={`relative h-6 w-11 shrink-0 rounded-full transition-colors disabled:opacity-60 ${value ? "bg-ds-brand-500" : "bg-ds-line"}`}
      >
        <span className={`absolute top-0.5 size-5 rounded-full bg-white transition-all ${value ? "left-[22px]" : "left-0.5"}`} />
      </button>
    </li>
  );
}

/** 임원 직함 범위: 칩 + 추가 (FR-113·132) */
function TitlesCard({ item, value, dirty, head, onChange, onReset }: FieldProps<string[]>) {
  const [text, setText] = useState("");
  const add = () => {
    const t = text.trim();
    if (t && !value.includes(t)) onChange([...value, t]);
    setText("");
  };
  return (
    <Card title="임원 직함 범위">
      <ul className="flex flex-wrap gap-1.5">
        {value.map((t) => (
          <li key={t}>
            <Chip>
              {t}
              <button type="button" aria-label={`${t} 빼기`} className="ml-1.5 text-ds-muted" onClick={() => onChange(value.filter((x) => x !== t))}>
                ×
              </button>
            </Chip>
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <input aria-label="추가할 직함" className={input} value={text} placeholder="직함 입력"
          onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), add())} />
        <button type="button" className={button.secondary} onClick={add}>+ 추가</button>
      </div>
      <p className="text-xs text-ds-muted">{item.note}</p>
      <Meta item={item} dirty={dirty} head={head} onReset={onReset} />
    </Card>
  );
}

/** 이 사유를 쓰는 메일 종류. 보류로 다루는 사유(영업팀에 넘어감)는 '(보류)'를 붙인다 */
function usedBy(rules: CriteriaData["rules"], reason: string): string {
  const excluded = rules.filter((m) => m.reasons.includes(reason)).map((m) => m.label);
  const held = rules.filter((m) => m.holds?.some((h) => h.endsWith(reason))).map((m) => `${m.label} (보류)`);
  return [...excluded, ...held].join(", ");
}

/** FR-106 발송 제외 사유 9개: 뜻과 어느 메일 종류에서 쓰는지 */
function ExclusionReasons({ rules }: { rules: CriteriaData["rules"] }) {
  return (
    <section aria-label="발송 제외 사유" className="flex flex-col gap-3 rounded-xl border border-ds-line bg-ds-surface p-5">
      <h2 className="text-base font-bold text-ds-strong">발송 제외 사유</h2>
      <p className="text-xs text-ds-muted">보내지 않는 이유는 모든 메일에서 이 이름으로 남습니다. 사유가 풀리면(이메일·동의·참석을 고치거나 명단·설문을 다시 올리면) 자동으로 다시 검사합니다.</p>
      <table className="w-full text-left text-[13px]">
        <thead className="text-xs text-ds-muted">
          <tr><th className="w-40 py-2">사유</th><th>뜻</th><th className="w-72">쓰는 메일</th></tr>
        </thead>
        <tbody>
          {EXCLUSION_REASONS.map((r) => (
            <tr key={r.reason} className="border-t border-ds-line align-top">
              <td className="py-2 font-medium text-ds-strong">{r.reason}</td>
              <td className="pr-3 text-ds-text">{r.meaning}</td>
              <td className="text-ds-muted">{usedBy(rules, r.reason) || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/* ---------------------------------------------------------------- 매니저 변경 요청 (본부장) */

/** 요청의 지금 값·새 값을 사람이 읽는 글로. 지금 값이 응답에 없으면 화면의 값을 쓴다 */
function requestValue(r: ChangeRequest, byKey: Record<string, Criterion>, which: "current" | "proposed"): string {
  const item = byKey[r.key];
  const v = which === "proposed" ? r.proposed_value : (r.current_value ?? item?.value ?? null);
  return formatValue(item?.type ?? "list", v, r.key);
}

function Requests({ requests, byKey, busy, onApply, onReject }: {
  requests: ChangeRequest[]; byKey: Record<string, Criterion>; busy: boolean;
  onApply: (r: ChangeRequest) => void; onReject: (r: ChangeRequest) => void;
}) {
  return (
    <section aria-label="변경 요청" className="flex flex-col gap-2 rounded-xl border border-ds-line bg-ds-surface p-5">
      <h2 className="text-base font-bold text-ds-strong">
        매니저 변경 요청 <span className="text-ds-muted">{requests.length}</span>
      </h2>
      <ul className="flex flex-col divide-y divide-ds-line">
        {requests.map((r) => (
          <li key={r.id} className="flex items-center justify-between gap-4 py-2.5">
            <div className="flex min-w-0 flex-col gap-0.5">
              <p className="text-sm font-medium text-ds-strong">{r.label}</p>
              <p className="text-sm text-ds-text">
                <span className="text-ds-muted">지금</span> {requestValue(r, byKey, "current")}
                <span className="mx-1.5 text-ds-muted">→</span>
                <span className="text-ds-muted">새 값</span> <span className="font-medium text-ds-strong">{requestValue(r, byKey, "proposed")}</span>
              </p>
              <p className="text-xs text-ds-muted">요청 {r.requested_by_name ?? r.requested_by} · {formatWhen(r.created_at)}</p>
              <p className="text-xs text-ds-text">이유: {r.reason}</p>
            </div>
            <div className="flex shrink-0 gap-2">
              <button type="button" className={button.secondary} disabled={busy} onClick={() => onReject(r)}>반려</button>
              <button type="button" className={button.primary} disabled={busy} onClick={() => onApply(r)}>적용</button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ---------------------------------------------------------------- 내 변경 요청 (매니저) */

const STATUS_TONE = { pending: "violet", applied: "brand", rejected: "danger" } as const;

/** 매니저가 보낸 요청의 결과: 대기·적용·반려와 그 이유. 상단 알림 '연락 기준 요청 결과'가 여기로 온다 */
function MyRequests({ requests, byKey }: { requests: ChangeRequest[]; byKey: Record<string, Criterion> }) {
  const waiting = requests.filter((r) => r.status === "pending").length;
  return (
    <section id="my-requests" aria-label="내 변경 요청" className="flex scroll-mt-20 flex-col gap-2 rounded-xl border border-ds-line bg-ds-surface p-5">
      <h2 className="text-base font-bold text-ds-strong">
        내 변경 요청 <span className="text-ds-muted">{requests.length}</span>
        {waiting > 0 && <span className="ml-2 text-xs font-normal text-ds-muted">본부장 확인을 기다리는 요청 {waiting}건</span>}
      </h2>
      <ul className="flex flex-col divide-y divide-ds-line">
        {requests.map((r) => (
          <li key={r.id} className="flex items-start justify-between gap-4 py-2.5">
            <div className="flex min-w-0 flex-col gap-0.5">
              <p className="text-sm font-medium text-ds-strong">
                {r.label} <span className="font-normal text-ds-text">· {requestValue(r, byKey, "proposed")}로 요청</span>
              </p>
              <p className="text-xs text-ds-muted">{formatWhen(r.created_at)} 요청 · 이유: {r.reason}</p>
              {r.status !== "pending" && (
                <p className={`text-xs ${r.status === "rejected" ? "text-red-700" : "text-ds-text"}`}>
                  {r.decided_by_name ?? r.decided_by} 님이 {formatWhen(r.decided_at)}에 {REQUEST_STATUS[r.status]}
                  {r.decision_note ? ` · ${r.status === "rejected" ? "반려 이유" : "메모"}: ${r.decision_note}` : ""}
                </p>
              )}
            </div>
            <Chip tone={STATUS_TONE[r.status]}>{REQUEST_STATUS[r.status]}</Chip>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ---------------------------------------------------------------- 창 */

function Modal({ title, onClose, children, wide = false }: { title: string; onClose: () => void; children: React.ReactNode; wide?: boolean }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}
        className={`flex max-h-[80vh] flex-col gap-4 overflow-y-auto rounded-xl bg-ds-surface p-6 shadow-xl ${wide ? "w-[760px]" : "w-[460px]"}`}>
        <h2 className="text-lg font-bold text-ds-strong">{title}</h2>
        {children}
      </div>
    </div>
  );
}

/** FR-105 ④ 바꿀 때 이유 필수 */
function ReasonDialog({ title, submit, summary, busy, onCancel, onSubmit, label = "바꾸는 이유 (필수)" }: {
  title: string; submit: string; summary: string[]; busy: boolean; onCancel: () => void; onSubmit: (reason: string) => void; label?: string;
}) {
  const [reason, setReason] = useState("");
  return (
    <Modal title={title} onClose={onCancel}>
      <ul className="flex flex-col gap-1 rounded-lg bg-ds-neutral px-3.5 py-3 text-[13px] text-ds-text">
        {summary.map((s) => <li key={s}>{s}</li>)}
      </ul>
      <label className="flex flex-col gap-1 text-sm font-medium text-ds-strong">
        {label}
        <textarea rows={3} className="rounded-lg border border-ds-line p-3 text-sm font-normal" value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      <div className="flex justify-end gap-2">
        <button type="button" className={button.secondary} onClick={onCancel}>취소</button>
        <button type="button" className={button.primary} disabled={busy || !reason.trim()} onClick={() => onSubmit(reason)}>{submit}</button>
      </div>
    </Modal>
  );
}

/** 저장 → 완료 모달. 일부만 실패하면 어떤 항목이 왜 안 됐는지 보여 준다 */
function DoneModal({ outcome, onClose }: { outcome: SaveOutcome; onClose: () => void }) {
  const requested = outcome.mode === "requested";
  return (
    <Modal title={outcome.failed.length ? "일부만 처리되었습니다" : requested ? "변경 요청을 보냈습니다" : "저장되었습니다"} onClose={onClose}>
      {outcome.done.length > 0 && (
        <p className="text-sm text-ds-text">
          {requested ? "본부장에게 알림이 갑니다: " : "바꾼 뒤 새로 만드는 초안부터 적용됩니다: "}
          {outcome.done.join(", ")}
        </p>
      )}
      {outcome.failed.length > 0 && (
        <ul role="alert" className="flex flex-col gap-1 rounded-lg bg-ds-danger-50 px-3.5 py-3 text-sm text-red-700">
          {outcome.failed.map((f) => <li key={f.key}>{f.label}: {f.message}</li>)}
        </ul>
      )}
      <div className="flex justify-end"><button type="button" className={button.primary} onClick={onClose}>확인</button></div>
    </Modal>
  );
}

/** FR-105 ④ 이전 값·새 값·누가·언제·이유 */
function HistoryModal({ rows, onClose }: { rows: CriteriaHistory[]; onClose: () => void }) {
  const show = (v: CriterionValue | null) => (Array.isArray(v) ? (v.length ? v.join(", ") : "없음") : typeof v === "boolean" ? (v ? "켜짐" : "꺼짐") : v === null ? "—" : String(v));
  return (
    <Modal title="변경 이력" onClose={onClose} wide>
      {rows.length === 0 ? (
        <p className="text-sm text-ds-muted">아직 바뀐 기준이 없습니다.</p>
      ) : (
        <table className="w-full text-left text-[13px]">
          <thead className="text-xs text-ds-muted">
            <tr><th className="py-2">언제</th><th>항목</th><th>이전 → 새 값</th><th>누가</th><th>이유</th></tr>
          </thead>
          <tbody>
            {rows.map((h) => (
              <tr key={h.id} className="border-t border-ds-line align-top">
                <td className="py-2 pr-2 whitespace-nowrap">{h.changed_at.slice(0, 16).replace("T", " ")}</td>
                <td className="pr-2">{h.label}<br /><span className="text-xs text-ds-muted">{ACTION_LABEL[h.action]}</span></td>
                <td className="pr-2">{show(h.old_value)} → {show(h.new_value)}</td>
                <td className="pr-2 whitespace-nowrap">{h.actor_name ?? h.actor}{h.requested_by ? <><br /><span className="text-xs text-ds-muted">요청 {h.requested_by_name ?? h.requested_by}</span></> : null}</td>
                <td>{h.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="flex justify-end"><button type="button" className={button.secondary} onClick={onClose}>닫기</button></div>
    </Modal>
  );
}
