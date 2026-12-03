"use client";

// 승인 맡기기 설정 (FR-115·116, 권한정책 v0.9 4.2). 본부장만 보고 쓴다.
// 기간·메일 종류·한 통씩 메일 포함 여부·맡길 사람을 정하고, 언제든 취소한다. 종료일이 지나면 저절로 닫힌다.
import { useState } from "react";

import { Chip } from "@/components/chip";
import { button, Caret } from "@/components/ds";

import { cancelDelegation, createDelegation } from "./actions";
import type { Delegate, Delegation, MailKind } from "./types";

const KINDS: { kind: MailKind; label: string }[] = [
  { kind: "thank_you", label: "감사 메일" }, { kind: "custom", label: "맞춤 연락" }, { kind: "answer", label: "답변 메일" },
  { kind: "regular", label: "정기 콘텐츠" }, { kind: "newsletter", label: "뉴스레터" },
];
const md = (iso: string) => `${iso.slice(5, 7)}.${iso.slice(8, 10)}`;
const field = "rounded-lg border border-ds-line bg-ds-surface px-3 py-2 text-sm text-ds-strong";

export function DelegationPanel({ delegations, delegates, asOf, onChanged }: {
  delegations: Delegation[]; delegates: Delegate[]; asOf: string; onChanged: (text: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [kinds, setKinds] = useState<MailKind[]>(["thank_you"]);
  const [start, setStart] = useState(asOf);
  const [end, setEnd] = useState(asOf);
  const [withIndividual, setWithIndividual] = useState(false);
  const [delegate, setDelegate] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const active = delegations.filter((d) => d.active);

  function toggleKind(k: MailKind, on: boolean) {
    setKinds((prev) => (on ? [...new Set([...prev, k])] : prev.filter((x) => x !== k)));
    setError(null);
  }

  async function save() {
    if (!kinds.length) { setError("맡길 메일 종류를 하나 이상 골라 주십시오"); return; }
    if (!start || !end) { setError("시작일과 종료일을 정해 주십시오"); return; }
    if (start > end) { setError("시작일이 종료일보다 늦을 수 없습니다"); return; }
    setBusy(true);
    const r = await createDelegation({ kinds, startDate: start, endDate: end, includeIndividual: withIndividual, delegate });
    setBusy(false);
    if (!r.ok) { setError(r.message); return; }
    setOpen(false);
    const who = delegates.find((x) => x.login_id === delegate)?.name ?? "운영 매니저";
    onChanged(`${md(start)} ~ ${md(end)} 동안 ${kinds.map((k) => KINDS.find((x) => x.kind === k)?.label).join(", ")} 승인을 ${who}에게 맡겼습니다.`);
  }

  async function cancel(d: Delegation) {
    const r = await cancelDelegation(d.id);
    onChanged(r.ok ? `${md(d.start_date)} ~ ${md(d.end_date)} ${d.kind_labels.join(", ")} 맡기기를 취소했습니다. 이 종류는 이제 본부장이 승인합니다.` : r.message);
  }

  return (
    <section className="flex flex-col gap-2 rounded-xl border border-ds-line bg-ds-surface">
      <div className="flex flex-wrap items-center gap-2 px-4 py-3">
        <h2 className="text-sm font-bold text-ds-strong">승인 맡기기</h2>
        <span className="text-xs text-ds-muted">본부장 부재 때 운영 매니저가 &lsquo;본부장 대신 승인&rsquo;할 수 있게 합니다</span>
        {active.length > 0 ? <Chip tone="warn">진행 중 {active.length}</Chip> : <Chip>맡긴 것 없음</Chip>}
        <button type="button" className={`${button.text} ml-auto`} aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "닫기" : "새로 맡기기"} <Caret />
        </button>
      </div>

      {open && (
        <div className="flex flex-col gap-3 border-t border-ds-line px-4 py-4 text-sm">
          <fieldset className="flex flex-wrap items-center gap-3">
            <legend className="mb-1.5 w-full font-medium text-ds-strong">메일 종류</legend>
            {KINDS.map(({ kind, label }) => (
              <label key={kind} className="flex items-center gap-1.5">
                <input type="checkbox" className="size-4 accent-ds-brand-500" checked={kinds.includes(kind)}
                  onChange={(e) => toggleKind(kind, e.target.checked)} />
                {label}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1"><span className="font-medium text-ds-strong">시작일</span>
              <input type="date" className={field} value={start} onChange={(e) => { setStart(e.target.value); setError(null); }} /></label>
            <label className="flex flex-col gap-1"><span className="font-medium text-ds-strong">종료일</span>
              <input type="date" className={field} value={end} onChange={(e) => { setEnd(e.target.value); setError(null); }} /></label>
            <label className="flex flex-col gap-1"><span className="font-medium text-ds-strong">맡길 사람</span>
              <select className={field} value={delegate} onChange={(e) => { setDelegate(e.target.value); setError(null); }}>
                <option value="">운영 매니저 누구나</option>
                {delegates.map((m) => <option key={m.login_id} value={m.login_id}>{m.name}</option>)}
              </select></label>
          </div>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" className="size-4 accent-ds-brand-500" checked={withIndividual}
              onChange={(e) => setWithIndividual(e.target.checked)} />
            한 통씩 확인할 메일(대표·임원·연락 희망 등)도 맡기기
          </label>
          <p className="text-xs text-ds-muted">영업팀에 넘어간 고객의 그 행사 메일은 맡겨도 본부장만 보낼 수 있습니다. 종료일이 지나면 저절로 닫히고, 아래에서 언제든 취소할 수 있습니다.</p>
          {error && <p role="alert" className="text-xs text-ds-danger-500">{error}</p>}
          <div className="flex justify-end gap-2">
            <button type="button" className={button.secondary} onClick={() => setOpen(false)}>취소</button>
            <button type="button" className={button.primary} disabled={busy} onClick={save}>{busy ? "저장하는 중…" : "맡기기"}</button>
          </div>
        </div>
      )}

      {delegations.length > 0 && (
        <ul className="divide-y divide-ds-line border-t border-ds-line text-sm">
          {delegations.slice(0, 6).map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5">
              <span className="tabular-nums text-ds-strong">{md(d.start_date)} ~ {md(d.end_date)}</span>
              <span>{d.kind_labels.join(", ")}</span>
              <span className="text-ds-muted">{d.delegate_name ?? d.delegate ?? "운영 매니저 누구나"} · {d.include_individual ? "한 통씩 메일 포함" : "한 통씩 메일 제외"}</span>
              {d.canceled_at ? <Chip>취소됨</Chip> : d.active ? <Chip tone="warn">진행 중</Chip> : <Chip>기간 밖</Chip>}
              {!d.canceled_at && d.end_date >= asOf && (
                <button type="button" className="ml-auto rounded-lg border border-ds-line px-2.5 py-1 text-xs font-medium"
                  onClick={() => cancel(d)}>취소</button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
