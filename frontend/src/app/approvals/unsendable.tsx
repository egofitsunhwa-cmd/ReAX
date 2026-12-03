"use client";

// 보낼 수 없는 메일: 승인해도 나가지 않는 메일을 승인 대기에서 따로 묶어 보여 주고, 한 번에 발송 제외로 정리한다. C 파트(한지원)
// - 이미 보냄: 이 행사 감사 메일을 보낸 기록이 있는 행사의 감사 메일 (승인하면 한 번 더 나간다)
// - 보낼 수 없음: 행사 후 7일이 지난 맞춤·답변 메일 (메일 정책상 보내지 않는다)
// 승인 버튼은 없다. 서버도 승인·발송을 막는다.
import { useState } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";

import { recipientLine } from "./format";
import type { QueueItem, UnsendableItem } from "./types";

const headOf = (reason: string) => reason.split(":")[0].trim();

export function UnsendableList({ items, onPreview, onCleanUp }: {
  items: UnsendableItem[]; onPreview: (it: QueueItem) => void; onCleanUp: (ids: number[]) => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);

  // 이유(이미 보냄 / 보낼 수 없음) → 행사·종류별 통 수
  const byReason = new Map<string, Map<string, number>>();
  for (const it of items) {
    const key = headOf(it.blocked_reason);
    const where = `${it.event_name ?? "행사 없음"} · ${it.kind_label}`;
    const m = byReason.get(key) ?? new Map<string, number>();
    m.set(where, (m.get(where) ?? 0) + 1);
    byReason.set(key, m);
  }

  async function cleanUp() {
    setBusy(true);
    await onCleanUp(items.map((i) => i.draft_id));
    setBusy(false);
    setAsking(false);
  }

  return (
    <section className="flex flex-col gap-2">
      <h2 className="flex flex-wrap items-baseline gap-x-2 text-sm font-bold text-ds-strong">
        보낼 수 없는 메일 {items.length}통
        <span className="font-normal text-ds-muted">승인해도 발송되지 않아 승인 대기 숫자에서 뺐습니다</span>
      </h2>
      <div className="flex flex-col gap-3 rounded-xl border border-ds-danger-500/40 bg-ds-danger-50 px-4 py-3.5 text-sm">
        <ul className="flex flex-col gap-1.5">
          {[...byReason].map(([reason, where]) => (
            <li key={reason} className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <Chip tone="danger">{reason}</Chip>
              <span className="text-ds-strong">
                {[...where].map(([w, n]) => `${w} ${n}통`).join(" · ")}
              </span>
            </li>
          ))}
        </ul>
        <p className="text-xs text-ds-muted">
          이미 보냄은 이 행사 감사 메일을 이미 보낸 기록이 있는 경우이고, 보낼 수 없음은 행사 후 7일이 지나 메일 정책상 보내지 않는 경우입니다.
          정리하면 발송 제외로 바뀌고 승인 이력에 남습니다.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={button.text} onClick={() => setOpen((v) => !v)}>
            {open ? "메일 목록 접기" : "메일 목록 보기"}
          </button>
          {asking ? (
            <span className="ml-auto flex items-center gap-2">
              <span className="text-ds-danger-500">{items.length}통을 발송 제외로 정리하시겠습니까?</span>
              <button type="button" className={button.text} onClick={() => setAsking(false)} disabled={busy}>취소</button>
              <button type="button" className={button.primary} onClick={cleanUp} disabled={busy}>
                {busy ? "정리하는 중…" : "정리하기"}
              </button>
            </span>
          ) : (
            <button type="button" className={`${button.primary} ml-auto`} onClick={() => setAsking(true)}>
              {items.length}통 한 번에 정리 (발송 제외)
            </button>
          )}
        </div>
        {open && (
          <ul className="divide-y divide-ds-line rounded-lg border border-ds-line bg-ds-surface">
            {items.map((it) => (
              <li key={it.draft_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-ds-strong">{it.kind_label} · {it.subject}</span>
                  <span className="block text-xs text-ds-muted">{recipientLine(it)}{it.event_name ? ` · ${it.event_name}` : ""}</span>
                  <span className="block text-xs text-ds-danger-500">{it.blocked_reason}</span>
                </span>
                <button type="button" className={button.text} onClick={() => onPreview(it)}>미리보기</button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
