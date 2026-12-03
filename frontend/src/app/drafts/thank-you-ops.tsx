"use client";

import { useState } from "react";

import { Chip, type ChipTone } from "@/components/chip";
import { button } from "@/components/ds";
import { fmtSchedule } from "@/lib/b/drafts";
import type { ThankYouMonitor } from "@/lib/b/types";

import {
  approveThankYou,
  runAutoSend,
  setAutoSend,
  setMaterialsApproval,
  virtualSend,
} from "./actions";

const STATE_TONE: Record<string, ChipTone> = {
  "발송 완료": "teal",
  "과거 발송": "teal",
  "발송 대기": "brand",
  "승인 대기": "warn",
  "승인 지연": "danger",
  "발송 지연": "danger",
  "일부 누락": "danger",
  미생성: "danger",
};

const sendSummary = (r: Record<string, number | string | undefined>) =>
  `가상 발송 ${r.sent ?? 0}건 · 미승인 ${r.not_approved ?? 0}건 · 예정 시각 전 ${r.not_due ?? 0}건 · 막힘 ${r.blocked ?? 0}건`;

/** 감사 메일 탭 전용: 발표 자료 강사 동의(FR-060), 문안 일괄·선택 승인, 가상 발송, 예약 자동 발송, 누락·지연(FR-062·063) */
export function ThankYouOps({
  m,
  approvedCount,
  selected,
  onClearSelection,
  onDone,
  isHead,
  canEdit,
}: {
  m: ThankYouMonitor | undefined;
  approvedCount: number;
  selected: number[];
  onClearSelection: () => void;
  onDone: (msg: string) => void;
  isHead: boolean;
  canEdit: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!m) return null;

  // 선택 일괄·자동 발송을 모르는 이전 서버는 draft_ids 를 무시하고 행사 전체를 처리해 버립니다 → 그런 서버에서는 기능을 막습니다.
  const legacy = !m.auto_send;
  const auto = m.auto_send ?? { enabled: false, last_run_at: null, last_result: null };

  async function run(fn: () => Promise<{ ok: true; msg: string } | { ok: false; message: string }>) {
    setBusy(true);
    setError("");
    const r = await fn();
    setBusy(false);
    if (r.ok) onDone(r.msg);
    else setError(r.message);
  }
  const ev = m.event_id;

  return (
    <section aria-label="감사 메일 운영" className="rounded-xl border border-ds-line bg-ds-canvas px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <Chip tone={STATE_TONE[m.state] ?? "neutral"}>{m.state}</Chip>
        <span className="text-xs text-ds-muted">
          발송 예정 {fmtSchedule(m.scheduled_send_at)} · 승인 {approvedCount}/{m.drafts} · 보냄(가상) {m.sent}
        </span>
        <label
          className="inline-flex cursor-pointer items-center gap-1.5 text-[13px] text-ds-text"
          title="강사가 발표 자료 공유에 동의한 경우에만 자료 링크를 넣습니다"
        >
          <input
            type="checkbox"
            checked={m.materials_approved}
            disabled={!canEdit || busy}
            onChange={(e) => {
              const next = e.target.checked; // 서버 응답을 기다리는 동안 값이 되돌려지므로 클릭 시점 값을 먼저 잡습니다
              void run(async () => {
                const r = await setMaterialsApproval(ev, next);
                if (!r.ok) return r;
                return {
                  ok: true as const,
                  msg: next
                    ? "발표 자료 공유를 승인으로 기록했고 초안에 자료 링크를 넣었습니다."
                    : "발표 자료 승인을 해제해 초안에서 자료 링크를 뺐습니다. 메일 승인은 다시 받아야 합니다.",
                };
              });
            }}
          />
          강사 발표 자료 동의
        </label>
        <span className="flex-1" />
        <button
          type="button"
          className={`${button.secondary} !h-8 !px-3.5 !text-[13px]`}
          disabled={!isHead || busy}
          title={isHead ? undefined : "승인은 본부장이 합니다"}
          onClick={() =>
            void run(async () => {
              const r = await approveThankYou(ev);
              if (!r.ok) return r;
              return {
                ok: true as const,
                msg: `문안 ${r.data.approved ?? 0}건 승인 · 한 통씩 확인 ${r.data.needs_individual ?? 0}건 남음 · 승인 불가 ${r.data.not_ready ?? 0}건`,
              };
            })
          }
        >
          문안 일괄 승인
        </button>
        <button
          type="button"
          className={`${button.secondary} !h-8 !px-3.5 !text-[13px]`}
          disabled={!isHead || busy}
          title="실제 메일은 보내지 않고 발송 처리만 기록합니다"
          onClick={() =>
            void run(async () => {
              const r = await virtualSend(ev);
              return r.ok ? { ok: true as const, msg: sendSummary(r.data) } : r;
            })
          }
        >
          가상 발송
        </button>
      </div>

      {legacy && (
        <div className="mt-2.5 rounded-lg bg-ds-surface px-3 py-2 text-xs text-ds-text">
          서버가 선택 일괄 처리·예약 자동 발송을 아직 지원하지 않습니다. 백엔드를 업데이트하면 사용할 수 있습니다.
        </div>
      )}
      {selected.length > 0 && !legacy && (
        <div
          role="group"
          aria-label="선택한 초안 일괄 처리"
          className="mt-2.5 flex items-center gap-2.5 rounded-[10px] border border-ds-brand-500 bg-ds-surface px-3 py-2"
        >
          <b className="text-sm font-medium">선택 {selected.length}건</b>
          <button
            type="button"
            className={`${button.secondary} !h-[30px] !px-3 !text-[13px]`}
            disabled={!isHead || busy}
            title={isHead ? undefined : "승인은 본부장이 합니다"}
            onClick={() =>
              void run(async () => {
                const r = await approveThankYou(ev, selected);
                if (!r.ok) return r;
                onClearSelection();
                return {
                  ok: true as const,
                  msg: `선택 승인 ${r.data.approved ?? 0}건 · 한 통씩 확인 ${r.data.needs_individual ?? 0}건 남음 · 승인 불가 ${r.data.not_ready ?? 0}건`,
                };
              })
            }
          >
            선택 승인
          </button>
          <button
            type="button"
            className={`${button.secondary} !h-[30px] !px-3 !text-[13px]`}
            disabled={!isHead || busy}
            title="승인된 것 중 예정 시각이 지난 것만 가상 발송합니다"
            onClick={() =>
              void run(async () => {
                const r = await virtualSend(ev, selected);
                if (!r.ok) return r;
                onClearSelection();
                return { ok: true as const, msg: `선택 ${sendSummary(r.data)}` };
              })
            }
          >
            선택 가상 발송
          </button>
          <button type="button" className="text-xs text-ds-info-500" onClick={onClearSelection}>
            선택 해제
          </button>
        </div>
      )}
      {!legacy && (
        <div aria-label="예약 자동 발송" className="mt-2.5 flex flex-wrap items-center gap-3">
          <label
            className="inline-flex cursor-pointer items-center gap-1.5 text-[13px] text-ds-text"
            title="켜 두면 서버가 정기적으로 점검해, 승인된 초안 중 예정 시각이 지난 것을 자동으로 가상 발송합니다. 승인은 자동으로 하지 않습니다."
          >
            <input
              type="checkbox"
              checked={auto.enabled}
              disabled={!isHead || busy}
              onChange={(e) => {
                const next = e.target.checked;
                void run(async () => {
                  const r = await setAutoSend(ev, next);
                  if (!r.ok) return r;
                  return {
                    ok: true as const,
                    msg: next
                      ? "예약 자동 발송을 켰습니다. 승인된 초안만 예정 시각에 가상 발송됩니다."
                      : "예약 자동 발송을 껐습니다.",
                  };
                });
              }}
            />
            예약 자동 발송 (승인된 초안만 · 예정 시각에)
          </label>
          <span className="text-xs text-ds-muted">
            {auto.enabled ? "켜짐" : "꺼짐"}
            {auto.last_run_at
              ? ` · 마지막 점검 ${fmtSchedule(auto.last_run_at)} · 발송 ${auto.last_result?.sent ?? 0}건 · 승인 대기 ${auto.last_result?.not_approved ?? 0}건`
              : ""}
          </span>
          {isHead && auto.enabled && (
            <button
              type="button"
              disabled={busy}
              className="text-xs text-ds-info-500"
              onClick={() =>
                void run(async () => {
                  const r = await runAutoSend();
                  if (!r.ok) return r;
                  const mine = r.data.find((x) => x.event_id === ev);
                  return {
                    ok: true as const,
                    msg: `자동 발송 점검 완료 · ${mine ? sendSummary(mine as Record<string, number>) : "이 행사는 점검 대상이 아닙니다"}`,
                  };
                })
              }
            >
              지금 점검
            </button>
          )}
        </div>
      )}
      {m.issues.length > 0 && (
        <ul aria-label="담당자 확인 필요" className="mt-2.5 grid gap-1 text-xs text-ds-warn-600">
          {m.issues.map((i) => (
            <li key={i}>• {i}</li>
          ))}
        </ul>
      )}
      {error && (
        <div role="alert" className="mt-2.5 rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">{error}</div>
      )}
    </section>
  );
}
