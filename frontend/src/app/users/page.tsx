// Figma 섹션 16:1863 "H-12 사용자·권한" — C(한지원) FR-167·168: ① 사용자 목록·역할 바꾸기(FR-167), ② 권한 표.
// ①의 인증 방식·사용자 초대(FR-166·169)와 ③ 알림(FR-178)은 담당이 정해지면 채운다.
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ds";
import { bFetch, errorText } from "@/lib/b/api";
import type { Role } from "@/lib/b/role";
import { ROLE_LABEL } from "@/lib/b/role";
import { getRole, getSession } from "@/lib/b/role-server";
import { PERMISSIONS, type Access } from "@/lib/c/permissions";
import type { RoleChange, UserRow } from "@/lib/c/users";

import { UserList } from "./user-list";

export const metadata: Metadata = { title: "사용자·권한" };

const ROLES: Role[] = ["head", "ops", "sales"];
const TONE = { yes: "brand", no: "neutral", partial: "warn" } as const;

export default function UsersPage() {
  return (
    <AppShell current="사용자·권한" breadcrumb="설정 / 사용자·권한" eventCount={null}>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-bold text-ds-strong">사용자·권한</h1>
        <p className="text-[13px] text-ds-muted">역할별 화면과 권한 · 서버에서도 역할 권한을 검증합니다 (NFR-007)</p>
      </div>
      <Suspense fallback={null}>
        <MyRole />
      </Suspense>
      <Suspense fallback={<p className="text-[13px] text-ds-muted">사용자 목록을 불러오는 중…</p>}>
        <Users />
      </Suspense>
      <PermissionTable />
    </AppShell>
  );
}

/** ① 사용자 목록 · 역할 바꾸기 (FR-167). 본부장·매니저만 (화면 자체가 영업팀에게 막혀 있고, 백엔드도 검사) */
async function Users() {
  const session = await getSession();
  if (!session || session.role === "sales") return null;
  const loaded = await Promise.all([
    bFetch<{ users: UserRow[] }>("/api/users"),
    bFetch<{ changes: RoleChange[] }>("/api/users/role-changes"),
  ]).then(
    ([u, c]) => ({ ok: true as const, users: u.users, changes: c.changes }),
    (e: unknown) => ({ ok: false as const, message: errorText(e) }),
  );
  if (!loaded.ok) {
    return <p role="alert" className="rounded-[10px] bg-ds-danger-50 px-3.5 py-3 text-[13px] text-ds-danger-500">{loaded.message}</p>;
  }
  return <UserList users={loaded.users} changes={loaded.changes} me={session.loginId} />;
}

async function MyRole() {
  const role = await getRole();
  return (
    <p className="rounded-[10px] bg-ds-info-50 px-3.5 py-3 text-[13px] text-ds-text">
      지금 로그인한 역할: <b>{ROLE_LABEL[role]}</b> · 아래 표의 {ROLE_LABEL[role]} 열이 내가 할 수 있는 일입니다.
    </p>
  );
}

function Cell({ a }: { a: Access }) {
  return <Badge tone={TONE[a.level]}>{a.text}</Badge>;
}

/** ② 권한 표 — FR-167·168 (기능 × 역할). 권한정책 v0.9 기준, 담당자 없는 요구사항(FR-171·172·174)은 넣지 않음 */
function PermissionTable() {
  return (
    <section aria-label="권한 표" className="rounded-xl border border-ds-line bg-ds-surface">
      <table className="w-full text-left text-[13px]">
        <thead className="text-xs text-ds-muted">
          <tr className="border-b border-ds-line">
            <th className="px-5 py-3 font-medium">기능</th>
            {ROLES.map((r) => (
              <th key={r} className="px-3 py-3 font-medium">{ROLE_LABEL[r]}</th>
            ))}
            <th className="px-5 py-3 font-medium">요구사항 · 담당</th>
          </tr>
        </thead>
        <tbody>
          {PERMISSIONS.map((p) => (
            <tr key={p.feature} className="border-b border-ds-line last:border-0">
              <td className="px-5 py-3 font-medium text-ds-strong">
                {p.feature}
                {p.note && <p className="mt-1 text-xs font-normal text-ds-warn-600">{p.note}</p>}
              </td>
              {ROLES.map((r) => (
                <td key={r} className="px-3 py-3"><Cell a={p.access[r]} /></td>
              ))}
              <td className="px-5 py-3 text-xs text-ds-muted">
                {p.req}
                <br />
                {p.owner}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="border-t border-ds-line px-5 py-3 text-xs text-ds-muted">
        기준: 권한정책 v0.9 (2026-12-02). 이 표는 보여 주기 전용이고, 실제 권한은 각 기능의 서버가 확인합니다.
      </p>
    </section>
  );
}
