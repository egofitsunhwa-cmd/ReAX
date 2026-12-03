// 대시보드 '영업 리드' 퍼널 — C(한지원), 지원 님 지시 (화면 점검 12-03).
// '영업 리드' 칸과 영업팀장 '영업 인계' 카드를 하나로 합쳤습니다. 세 역할 모두 같은 숫자를 봅니다.
import Link from "next/link";

import { bFetch } from "@/lib/b/api";

export type Funnel = { handed: number; responded: number; entered: number };

const STEPS: { key: keyof Funnel; label: string; hint: string }[] = [
  { key: "handed", label: "넘김", hint: "영업으로 넘긴 건" },
  { key: "responded", label: "대응", hint: "그중 영업팀이 대응한 건 (상태를 바꿨거나 결과를 입력함)" },
  { key: "entered", label: "결과 입력", hint: "그중 영업팀이 후속 처리 결과를 입력한 건" },
];

/** 앞 단계 대비 비율(%). 앞 단계가 0이면 0. */
export function stepRate(value: number, prev: number) {
  return prev ? Math.round((value / prev) * 100) : 0;
}

export async function SalesLeadFunnel() {
  const funnel = await bFetch<Funnel>("/api/sales/funnel").catch(() => null);
  return <FunnelTile funnel={funnel} />;
}

export function FunnelTile({ funnel }: { funnel: Funnel | null }) {
  return (
    <dl className="flex min-w-0 flex-1 flex-col gap-1.5 rounded-xl border border-ds-line bg-ds-surface px-5 py-4">
      <div className="flex items-center gap-2">
        <dt className="min-w-0 flex-1 text-xs text-ds-muted">영업 리드</dt>
        <Link href="/sales" className="text-xs text-ds-muted hover:text-ds-strong hover:underline">
          영업 인계 →
        </Link>
      </div>
      {funnel === null ? (
        <dd className="text-sm text-ds-muted">영업 숫자를 불러오지 못했습니다.</dd>
      ) : (
        <dd className="flex flex-col gap-1" aria-label="영업 리드 퍼널">
          {STEPS.map(({ key, label, hint }, i) => {
            const value = funnel[key];
            const prev = i === 0 ? value : funnel[STEPS[i - 1].key];
            const width = funnel.handed ? Math.max((value / funnel.handed) * 100, value ? 4 : 0) : 0;
            return (
              <div key={key} title={hint} className="flex items-center gap-2">
                <span className="w-14 shrink-0 text-xs text-ds-text">{label}</span>
                <div className="h-2 min-w-0 flex-1 overflow-hidden rounded bg-ds-neutral">
                  <div className="h-2 rounded bg-ds-brand-500" style={{ width: `${width}%` }} />
                </div>
                <span className="w-[74px] shrink-0 text-right text-xs whitespace-nowrap">
                  <b className="font-bold text-ds-strong">{value}건</b>
                  {i > 0 && <span className="text-ds-muted"> · {stepRate(value, prev)}%</span>}
                </span>
              </div>
            );
          })}
        </dd>
      )}
    </dl>
  );
}
