import { KIND_LABEL, KIND_POLICY } from "@/lib/b/drafts";
import type { DraftKind } from "@/lib/b/types";

/** 지금 보고 있는 메일 종류의 대상·발송 시점·승인권자 */
export function MailPolicy({ kind }: { kind: DraftKind }) {
  const p = KIND_POLICY[kind];
  const rows = [
    ["대상", p.target],
    ["발송", p.timing],
    ["승인", p.approval],
  ];
  return (
    <section aria-label="발송 정책" className="rounded-xl border border-ds-line bg-ds-surface px-4 py-3">
      <h2 className="mb-1.5 text-[13px] font-bold text-ds-strong">{KIND_LABEL[kind]} 발송 정책</h2>
      <dl className="grid grid-cols-[40px_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs leading-[18px]">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-ds-muted">{k}</dt>
            <dd className="text-ds-text">{v}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-1.5 text-xs text-ds-muted">
        본부장이 승인을 맡긴 기간에는 운영 매니저가 승인 현황에서 대신 승인합니다. 기한이 지나도 자동 승인하지 않습니다.
      </p>
    </section>
  );
}
