"use client";

import { useEffect, useState } from "react";

import { button, Badge } from "@/components/ds";
import { maskedTo } from "@/lib/b/drafts";
import type { DraftPreview } from "@/lib/b/types";

import { fetchPreview, rejectDraft } from "./actions";
import type { GroupPreview, Problem, QueueItem } from "./types";

/** 팀 미리보기 창과 같은 모양의 가운데 창 (발송 일정 화면도 같이 씀) */
export function Modal({ label, onClose, children, footer }: {
  label: string; onClose: () => void; children: React.ReactNode; footer?: React.ReactNode;
}) {
  return (
    <>
      <div className="fixed inset-0 z-40 bg-ds-strong/35" onClick={onClose} />
      <div role="dialog" aria-modal="true" aria-label={label}
        className="fixed top-1/2 left-1/2 z-[41] flex max-h-[86vh] w-[560px] max-w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-xl bg-ds-surface shadow-[0_16px_48px_rgba(0,0,0,0.2)]">
        <div className="flex items-center justify-between border-b border-ds-line px-5 py-[18px]">
          <h3 className="text-base font-bold text-ds-strong">{label}</h3>
          <button type="button" onClick={onClose} aria-label="닫기" className="text-[22px] leading-none text-ds-muted">×</button>
        </div>
        <div className="flex flex-col gap-3 overflow-auto px-5 py-4 text-sm">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-ds-line px-5 py-3.5">{footer}</div>}
      </div>
    </>
  );
}

/** 승인 확인 창 (FR-112 ④): 몇 통을 승인하는지, 빠진 메일과 이유, [승인 후 발송 대기로] */
export function ApproveDialog({
  title, count, delegated, preview, problems, busy, subjectOf, onConfirm, onClose,
}: {
  title: string; count: number; delegated: boolean; preview: GroupPreview | null; problems: Problem[];
  busy: boolean; subjectOf: (id: number) => string; onConfirm: () => void; onClose: () => void;
}) {
  return (
    <Modal label={title} onClose={onClose} footer={
      <>
        <button type="button" className={button.secondary} onClick={onClose}>취소</button>
        <button type="button" className={button.primary} disabled={busy || count === 0} onClick={onConfirm}>
          {busy ? "승인하는 중…" : "승인 후 발송 대기로"}
        </button>
      </>
    }>
      <p>
        <b className="text-ds-strong">{count}통</b>을 승인하시겠습니까? 승인하면 <b className="text-ds-strong">발송 대기</b>가 되고, 예정 시각이 되면 발송 일정 화면에서 가상 발송됩니다.
        {delegated && " 기록에는 '본부장 대신 승인'으로 남습니다."}
      </p>
      {preview && <p className="text-xs text-ds-muted">정책 검사: 묶음에 든 메일은 모두 통과했습니다. 경고가 있는 메일은 한 통씩 확인으로 빠집니다.</p>}
      <p className="text-xs text-ds-muted">
        발송 조건 재검증: 승인 직전에 참석·이메일·수신 동의를 다시 확인합니다. 그사이 바뀐 메일은 승인하지 않고 이유를 보여 줍니다.
      </p>
      {preview && preview.left_out.length > 0 && (
        <div className="rounded-lg bg-ds-canvas px-3.5 py-3 text-xs">
          <p className="mb-1 font-medium text-ds-strong">이번에 빠지는 메일 {preview.left_out.length}통 (승인 대기에 남습니다)</p>
          <ul className="flex flex-col gap-1 text-ds-muted">
            {preview.left_out.slice(0, 8).map((x) => <li key={x.draft_id}><span className="text-ds-text">{subjectOf(x.draft_id)}</span> — {x.reason}</li>)}
            {preview.left_out.length > 8 && <li>외 {preview.left_out.length - 8}통</li>}
          </ul>
        </div>
      )}
      {problems.length > 0 && (
        <div role="alert" className="rounded-lg bg-ds-danger-50 px-3.5 py-3 text-xs text-ds-danger-500">
          <p className="mb-1 font-medium">아무것도 승인하지 않았습니다. 아래를 먼저 확인해 주십시오.</p>
          <ul className="flex flex-col gap-1">{problems.map((p) => <li key={p.draft_id}>{subjectOf(p.draft_id)} — {p.reason}</li>)}</ul>
        </div>
      )}
    </Modal>
  );
}

/** 반려 창 (FR-117): 이유를 꼭 적는다. 메일이 바뀌면 부모가 key 로 새로 그려 입력이 비워진다. */
export function RejectDialog({ item, onClose, onDone }: { item: QueueItem; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (reason.trim().length < 2) { setError("반려 이유를 적어 주십시오"); return; }
    setBusy(true);
    const r = await rejectDraft(item.draft_id, reason.trim());
    setBusy(false);
    if (r.ok) onDone(); else setError(r.message);
  }

  return (
    <Modal label="반려하기" onClose={onClose} footer={
      <>
        <button type="button" className={button.secondary} onClick={onClose}>취소</button>
        <button type="button" className="rounded-[10px] bg-ds-danger-500 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          disabled={busy} onClick={submit}>{busy ? "반려하는 중…" : "반려"}</button>
      </>
    }>
      <p className="text-ds-muted">{item.subject}</p>
      <label className="flex flex-col gap-1.5">
        <span className="font-medium text-ds-strong">반려 이유</span>
        <textarea rows={4} value={reason} aria-invalid={!!error}
          onChange={(e) => { setReason(e.target.value); setError(null); }}
          placeholder="예: 인사말이 너무 깁니다. 첫 문단을 줄여 주십시오"
          className="w-full rounded-lg border border-ds-line bg-ds-surface px-3.5 py-2.5 text-sm text-ds-strong aria-invalid:border-ds-danger-500" />
      </label>
      {error && <p className="text-xs text-ds-danger-500">{error}</p>}
      <p className="text-xs text-ds-muted">반려된 메일은 문안을 고친 뒤 다시 요청하면 승인 대기로 돌아옵니다.</p>
    </Modal>
  );
}

/** 미리보기 (B 미리보기 API). 팀 미리보기 창처럼 이메일은 가린다 (NFR-006). */
export function PreviewDialog({ item, onClose }: { item: QueueItem; onClose: () => void }) {
  const [mail, setMail] = useState<DraftPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    fetchPreview(item.draft_id).then((r) => {
      if (!alive) return;
      if (r.ok) setMail(r.data); else setError(r.message);
    });
    return () => { alive = false; };
  }, [item.draft_id]);

  const name = item.recipient.name;
  return (
    <Modal label={`${item.kind_label} 미리보기 · 실제 발송 형태 (가상)`} onClose={onClose}>
      {error && <p className="text-ds-danger-500">{error}</p>}
      {!mail && !error && <p className="text-ds-muted">불러오는 중…</p>}
      {mail && (
        <>
          <dl className="grid grid-cols-[96px_1fr] gap-x-3 gap-y-2 text-[13px]">
            <dt className="text-ds-muted">보내는 사람</dt><dd>{mail.from.replace(/<.*>/, "").trim()}</dd>
            <dt className="text-ds-muted">받는 사람</dt>
            <dd>{maskedTo(mail.to, null, undefined).replace(/^구독자/, name ?? "참가자")}</dd>
            <dt className="text-ds-muted">제목</dt><dd>{mail.subject}</dd>
          </dl>
          <pre className="rounded-lg bg-ds-canvas px-4 py-3.5 leading-[1.6] whitespace-pre-wrap">{mail.body}</pre>
          <p className="text-xs text-ds-muted">
            <Badge>가상 발송</Badge> 실제 메일은 보내지 않습니다.
          </p>
        </>
      )}
    </Modal>
  );
}
