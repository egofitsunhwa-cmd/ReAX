// 승인 숫자 카드 4개의 내용 (화면 없이 계산만). C 파트(한지원)
import type { Queue } from "./types";

export type KpiCard = { label: string; value: string; sub?: string; href: string; danger?: boolean };

/** 서버 응답 → 카드 4개. 승인 완료의 보낸 여부는 메일 초안 화면에서 본다. */
export function approvalCards(q: Pick<Queue, "summary" | "rejected">): KpiCard[] {
  const s = q.summary;
  const fixed = q.rejected.filter((r) => r.fixed).length;
  return [
    { label: "승인 대기", value: `${s.total}통`, sub: s.individual ? `한 통씩 확인 ${s.individual}통` : undefined, href: "/approvals" },
    { label: "지연", value: `${s.delayed}통`, sub: "보낼 예정 시각이 지남", href: "/approvals", danger: s.delayed > 0 },
    {
      label: "승인 완료",
      value: s.approved === undefined ? "—" : `${s.approved}통`,
      sub: s.approved_today === undefined ? undefined : `오늘 ${s.approved_today}통 · 보낸 여부는 메일 초안`,
      href: "/drafts",
    },
    { label: "반려", value: `${q.rejected.length}통`, sub: fixed ? `고친 메일 ${fixed}통` : undefined, href: "/approvals?tab=rejected" },
  ];
}
