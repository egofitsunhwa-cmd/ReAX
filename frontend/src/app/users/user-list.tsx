"use client";

// C(한지원) FR-167 H-12 ① 사용자 목록. 역할 바꾸기는 지원 님 결정(2026-12-03)으로 화면에서 뺐다 (백엔드 API는 그대로).
// 인증 방식·사용자 초대(FR-166·169)는 담당이 정해지면 채운다.
import Link from "next/link";

import { Badge } from "@/components/ds";
import { ROLE_FULL } from "@/lib/b/role";
import { delegationBadge, type DelegationLite } from "@/lib/c/delegation-badge";
import { ROLE_TONE, shortTime, type RoleChange, type UserRow } from "@/lib/c/users";

/** D-1: 본부장에게 승인을 맡은 운영 매니저 표시 (FR-112·115). 누르면 승인 화면의 승인 맡기기 칸 */
function Delegated({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <Link href="/approvals" className="mt-1.5 block w-fit rounded-full bg-ds-warn-50 px-2 py-0.5 text-[11px] font-medium text-ds-warn-600 hover:underline">
      {text}
    </Link>
  );
}

export function UserList({ users, changes, me, delegations = [] }: {
  users: UserRow[]; changes: RoleChange[]; me: string; delegations?: DelegationLite[];
}) {
  return (
    <>
      <section aria-label="사용자 목록" className="rounded-xl border border-ds-line bg-ds-surface">
        <table className="w-full text-left text-[13px]">
          <thead className="text-xs text-ds-muted">
            <tr className="border-b border-ds-line">
              <th className="px-5 py-3 font-medium">사용자</th>
              <th className="px-3 py-3 font-medium">역할</th>
              <th className="px-3 py-3 font-medium">마지막 접속</th>
              <th className="px-3 py-3 font-medium">상태</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.login_id} className="border-b border-ds-line last:border-0">
                <td className="px-5 py-3">
                  <p className="font-medium text-ds-strong">{u.name}{u.login_id === me && <span className="ml-1 text-xs text-ds-muted">(나)</span>}</p>
                  <p className="text-xs text-ds-muted">{u.login_id}</p>
                </td>
                <td className="px-3 py-3">
                  <Badge tone={ROLE_TONE[u.role]}>{ROLE_FULL[u.role]}</Badge>
                  <Delegated text={delegationBadge(u, delegations)} />
                </td>
                <td className="px-3 py-3 text-ds-text">{shortTime(u.last_login_at)}</td>
                <td className="px-3 py-3">{u.active ? <Badge tone="brand">활성</Badge> : <Badge>꺼짐</Badge>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <ChangeLog changes={changes} />
    </>
  );
}

function ChangeLog({ changes }: { changes: RoleChange[] }) {
  if (changes.length === 0) return null;
  return (
    <section aria-label="역할 변경 기록" className="rounded-xl border border-ds-line bg-ds-surface px-5 py-4">
      <h2 className="mb-2 text-sm font-bold text-ds-strong">역할 변경 기록</h2>
      <ul className="flex flex-col gap-1.5 text-[13px] text-ds-text">
        {changes.slice(0, 10).map((c) => (
          <li key={c.id}>
            <span className="text-ds-muted">{shortTime(c.changed_at)}</span> · {c.name}: {ROLE_FULL[c.old_role]} → <b>{ROLE_FULL[c.new_role]}</b>
            <span className="text-ds-muted"> (바꾼 사람 {c.changed_by_name}{c.reason ? ` · ${c.reason}` : ""})</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
