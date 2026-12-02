"use client";

import { maskedTo, type Names } from "@/lib/b/drafts";
import type { DraftPreview } from "@/lib/b/types";

/** 미리보기: 이 화면에서만 이름·직함이 결합된 실제 문안을 보여 줍니다 (NFR-006). 이메일은 가립니다. */
export function PreviewModal({
  p,
  participantId,
  names,
  onClose,
}: {
  p: DraftPreview;
  participantId: string | null;
  names: Names;
  onClose: () => void;
}) {
  return (
    <>
      <div className="fixed inset-0 z-40 bg-ds-strong/35" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="미리보기"
        className="fixed top-1/2 left-1/2 z-[41] flex max-h-[86vh] w-[640px] max-w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-xl bg-ds-surface shadow-[0_16px_48px_rgba(0,0,0,0.2)]"
      >
        <div className="flex items-center justify-between border-b border-ds-line px-5 py-[18px]">
          <h3 className="text-base font-bold text-ds-strong">미리보기 · 실제 발송 형태 (가상)</h3>
          <button type="button" onClick={onClose} aria-label="닫기" className="text-[22px] leading-none text-ds-muted">×</button>
        </div>
        <div className="overflow-auto px-5 pt-2 pb-5">
          <dl className="my-3 grid grid-cols-[96px_1fr] gap-x-3 gap-y-2 text-[13px]">
            <dt className="text-ds-muted">보내는 사람</dt>
            <dd>{p.from.replace(/<.*>/, "").trim()}</dd>
            <dt className="text-ds-muted">받는 사람</dt>
            <dd>{maskedTo(p.to, participantId, names)}</dd>
            <dt className="text-ds-muted">제목</dt>
            <dd>{p.subject}</dd>
          </dl>
          <pre className="rounded-lg bg-ds-canvas px-4 py-3.5 leading-[1.6] whitespace-pre-wrap">{p.body}</pre>
          {p.links.length > 0 && (
            <p className="mt-2 text-xs text-ds-muted">링크 {p.links.length}개: {p.links.join(" · ")}</p>
          )}
          <p className="mt-2 text-xs text-ds-muted">이 미리보기에서만 이름·직함이 합쳐집니다. 실제 메일은 보내지 않습니다.</p>
        </div>
      </div>
    </>
  );
}
