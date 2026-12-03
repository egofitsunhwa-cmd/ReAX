// 승인 숫자 카드 4개: 승인 대기 · 지연 · 승인 완료 · 반려 (FR-110·117·120). C 파트(한지원)
// 영업 인계 화면의 숫자 카드와 같은 모양. 대시보드와 승인 현황 화면이 같이 쓴다. 누르면 해당 목록으로 간다.
import Link from "next/link";
import { Suspense } from "react";

import { bFetch } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";

import { type KpiCard, approvalCards } from "./kpis";
import type { Queue } from "./types";

export function KpiCards({ cards, cols = 4 }: { cards: KpiCard[]; cols?: 2 | 4 }) {
  return (
    <div className={`grid gap-3 ${cols === 2 ? "grid-cols-2" : "grid-cols-4"}`}>
      {cards.map((c) => (
        <Link key={c.label} href={c.href} aria-label={`${c.label} ${c.value}`}
          className="flex flex-col gap-1.5 rounded-xl border border-ds-line bg-ds-surface px-4 py-3.5 hover:border-ds-brand-500">
          <span className="text-xs text-ds-muted">{c.label}</span>
          <span className="flex flex-wrap items-baseline gap-x-2">
            <span className={`text-2xl font-bold ${c.danger ? "text-ds-danger-500" : "text-ds-strong"}`}>{c.value}</span>
            {c.sub && <span className={`text-xs ${c.danger ? "text-ds-danger-500" : "text-ds-brand-600"}`}>{c.sub}</span>}
          </span>
        </Link>
      ))}
    </div>
  );
}

/** 대시보드용: 직접 불러와서 2×2 카드로 보여 준다. 실패해도 대시보드를 막지 않는다. */
export function ApprovalKpis() {
  return (
    <Suspense fallback={<p className="text-sm text-ds-muted">불러오는 중입니다.</p>}>
      <Loaded />
    </Suspense>
  );
}

async function Loaded() {
  if ((await getRole()) === "sales") return <p className="text-sm text-ds-muted">승인 현황은 본부장·운영 매니저 화면입니다.</p>;
  const q = await bFetch<Queue>("/api/approvals").catch(() => null);
  return (
    <>
      {q ? <KpiCards cards={approvalCards(q)} cols={2} /> : <p className="text-sm text-ds-muted">승인 현황을 불러오지 못했습니다.</p>}
      <Link href="/approvals" className="self-start px-4 py-2 text-sm font-medium text-ds-brand-600">승인 현황으로 이동 →</Link>
    </>
  );
}
