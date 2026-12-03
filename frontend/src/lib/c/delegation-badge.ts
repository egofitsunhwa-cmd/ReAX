// C(한지원) FR-167·112 사용자 목록의 "승인 맡음" 표시 — 승인 쪽 GET /api/approvals/delegations 결과를 사람별로 읽는다.
import type { Role } from "@/lib/b/role";

export type DelegationLite = {
  delegate: string | null;
  kind_labels: string[];
  include_individual: boolean;
  start_date: string;
  end_date: string;
  active: boolean;
};

const md = (iso: string) => `${iso.slice(5, 7)}.${iso.slice(8, 10)}`;

/** 이 운영 매니저가 지금 본부장에게 승인을 맡아 있는지. 맡길 사람을 비워 두면 운영 매니저 누구나. 없으면 null */
export function delegationBadge(user: { login_id: string; role: Role; active: boolean }, delegations: DelegationLite[]): string | null {
  if (user.role !== "ops" || !user.active) return null;
  const mine = delegations.filter((d) => d.active && (d.delegate === null || d.delegate === "" || d.delegate === user.login_id));
  if (!mine.length) return null;
  const d = mine[0];
  const kinds = [...new Set(mine.flatMap((x) => x.kind_labels))].join("·");
  return `승인 맡음 · ${md(d.start_date)}~${md(d.end_date)} · ${kinds}${mine.some((x) => x.include_individual) ? " (한 통씩 포함)" : ""}`;
}
