import Link from "next/link";

import { Badge } from "@/components/ds";

import type { SummaryLine } from "./summary";

/** 참가자 요약(FR-183): 저장된 사실을 줄마다 출처와 함께 보여 줍니다. 담당자가 확인할 줄은 표시합니다. */
export function SummaryCard({ lines, notice, canAnswer = true }: { lines: SummaryLine[]; notice?: string; canAnswer?: boolean }) {
  const attention = lines.filter((l) => l.attention).length;
  return (
    <section aria-label="참가자 요약" className="flex min-w-0 flex-1 flex-col gap-3.5 rounded-xl border border-ds-line bg-ds-surface p-5">
      <div className="flex items-center gap-2">
        <h2 className="min-w-0 flex-1 text-base font-bold text-ds-strong">참가자 요약</h2>
        {attention > 0 && <Badge tone="warn">확인 필요 {attention}</Badge>}
      </div>
      {notice && <p className="rounded-lg bg-ds-neutral px-3 py-2 text-xs text-ds-muted">{notice}</p>}
      <dl className="flex flex-col">
        {lines.map((l) => (
          <div key={l.key} className="flex items-start gap-3 border-b border-ds-line py-2 last:border-0">
            <dt className="w-[92px] shrink-0 text-xs text-ds-muted">{l.label}</dt>
            <dd className="min-w-0 flex-1">
              <p className={`text-sm break-words ${l.attention ? "text-ds-warn-600" : "text-ds-strong"}`}>{l.text}</p>
              <p className="text-[11px] text-ds-muted">
                출처: {l.source}
                {l.action && canAnswer && (
                  <>
                    {" · "}
                    <Link href={l.action.href} className="font-medium text-ds-brand-600 hover:underline">
                      {l.action.label} →
                    </Link>
                  </>
                )}
              </p>
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
