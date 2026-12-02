"use client";

import { useEffect, useState } from "react";

import { Chip, type ChipTone } from "@/components/chip";
import { button } from "@/components/ds";
import { fmtSchedule } from "@/lib/b/drafts";
import type { BatchKind, BatchResult, BatchStatus } from "@/lib/b/types";

import { approveBatch, fetchBatchStatus, virtualSendBatch } from "./actions";

export type BatchScope = { kind: BatchKind; eventId?: string; issueDate?: string };

const RULE: Record<BatchKind, string> = {
  custom: "행사 후 영업일 3일째 09:00 목표 · 7일 안에만 발송 · 행사마다 문안 승인",
  answer: "수신 미동의 질문자에게 질문 답변만 · 서비스 소개 없음 · 행사마다 문안 승인",
  regular: "월요일 09:00 · 직전 금요일 15:00까지 미승인이면 알림 · 회차마다 문안 1번 승인",
  newsletter: "매월 첫째 월요일 09:00 · 모두 같은 내용 · 회차마다 문안 1번 승인",
};

function stateOf(s: BatchStatus): { label: string; tone: ChipTone } {
  if (s.drafts === 0) return { label: "초안 없음", tone: "neutral" };
  if (s.expired) return { label: "기한 초과", tone: "danger" };
  if (s.delay["승인 지연"]) return { label: "승인 지연", tone: "danger" };
  if (s.delay["발송 지연"]) return { label: "발송 지연", tone: "danger" };
  if (s.unapproved) return { label: s.approval_alert_due ? "승인 알림 대상" : "승인 대기", tone: "warn" };
  if (s.unsent) return { label: "발송 대기", tone: "brand" };
  return { label: "발송 완료", tone: "teal" };
}

const sendSummary = (r: BatchResult) =>
  `가상 발송 ${r.sent ?? 0}건 · 미승인 ${r.not_approved ?? 0}건 · 예정 시각 전 ${r.not_due ?? 0}건 · 막힘 ${r.blocked ?? 0}건` +
  (r.expired ? ` · 기한(7일) 지나 제외 ${r.expired}건` : "") +
  (r.recheck_failed ? ` · 직전 확인 불일치 ${r.recheck_failed}건` : "");

/** 맞춤 연락·답변 메일(행사), 정기 콘텐츠·뉴스레터(회차)의 승인·가상 발송·일정 (메일 정책 §3.2~3.6·§6) */
export function BatchOps({
  scope,
  stamp,
  approvedCount,
  selected,
  onClearSelection,
  onDone,
  isHead,
}: {
  scope: BatchScope;
  /** 초안이 바뀌면 달라지는 값 — 현황을 다시 읽는 신호 */
  stamp: string;
  approvedCount: number;
  selected: number[];
  onClearSelection: () => void;
  onDone: (msg: string) => void;
  isHead: boolean;
}) {
  const key = `${scope.kind}:${scope.eventId ?? ""}:${scope.issueDate ?? ""}:${stamp}`;
  const [box, setBox] = useState<{ key: string; data: BatchStatus } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    void fetchBatchStatus(scope).then((r) => {
      if (alive && r.ok) setBox({ key, data: r.data });
    });
    return () => {
      alive = false;
    };
    // scope 는 key 에 이미 들어 있다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const st = box && box.key === key ? box.data : null;

  async function run(fn: () => Promise<{ ok: true; msg: string } | { ok: false; message: string }>) {
    setBusy(true);
    setError("");
    const r = await fn();
    setBusy(false);
    if (r.ok) onDone(r.msg);
    else setError(r.message);
  }
  const approveText = (verb: string, r: BatchResult) =>
    `${verb} ${r.approved ?? 0}건 · 한 통씩 확인 ${r.needs_individual ?? 0}건 남음 · 승인 불가 ${r.not_ready ?? 0}건` +
    (r.expired ? ` · 기한(7일) 지나 제외 ${r.expired}건` : "");
  const state = st ? stateOf(st) : null;

  return (
    <section aria-label="메일 운영" className="rounded-xl border border-ds-line bg-ds-canvas px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        {state && <Chip tone={state.tone}>{state.label}</Chip>}
        <span className="text-xs text-ds-muted">
          {st
            ? `발송 예정 ${fmtSchedule(st.scheduled_send_at)}${st.deadline_at ? ` · 기한 ${fmtSchedule(st.deadline_at)}` : ""} · 승인 ${approvedCount}/${st.drafts} · 보냄(가상) ${st.sent}`
            : "현황을 불러오는 중…"}
        </span>
        <span className="flex-1" />
        <button
          type="button"
          className={`${button.secondary} !h-8 !px-3.5 !text-[13px]`}
          disabled={!isHead || busy}
          title={isHead ? undefined : "승인은 본부장이 합니다"}
          onClick={() =>
            void run(async () => {
              const r = await approveBatch(scope);
              return r.ok ? { ok: true as const, msg: approveText("문안", r.data) } : r;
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
              const r = await virtualSendBatch(scope);
              return r.ok ? { ok: true as const, msg: sendSummary(r.data) } : r;
            })
          }
        >
          가상 발송
        </button>
      </div>
      <p className="mt-1.5 text-xs text-ds-muted">{RULE[scope.kind]}</p>

      {selected.length > 0 && (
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
            onClick={() =>
              void run(async () => {
                const r = await approveBatch(scope, selected);
                if (!r.ok) return r;
                onClearSelection();
                return { ok: true as const, msg: approveText("선택 승인", r.data) };
              })
            }
          >
            선택 승인
          </button>
          <button
            type="button"
            className={`${button.secondary} !h-[30px] !px-3 !text-[13px]`}
            disabled={!isHead || busy}
            onClick={() =>
              void run(async () => {
                const r = await virtualSendBatch(scope, selected);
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
      {st && st.issues.length > 0 && (
        <ul aria-label="담당자 확인 필요" className="mt-2.5 grid gap-1 text-xs text-ds-warn-600">
          {st.issues.map((i) => (
            <li key={i}>• {i}</li>
          ))}
        </ul>
      )}
      {error && (
        <div role="alert" className="mt-2.5 rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
    </section>
  );
}
