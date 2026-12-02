"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

import { setRole } from "@/app/role-actions";
import { ROLE_LABEL, ROLES, type Role } from "@/lib/b/role";

/** 상단바 우측 역할 칩. 로그인(팀 공용 인증) 연동 전까지의 임시 권한 전환입니다. */
export function RoleSwitch({ role }: { role: Role }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  return (
    <select
      aria-label="권한 전환(임시)"
      title="로그인 연동 전 임시 권한 전환"
      value={role}
      disabled={pending}
      onChange={(e) =>
        start(async () => {
          await setRole(e.target.value);
          router.refresh();
        })
      }
      className="cursor-pointer appearance-none rounded-full bg-ds-neutral px-2.5 py-1 text-center text-xs font-medium text-ds-muted"
    >
      {ROLES.map((r) => (
        <option key={r} value={r}>
          {ROLE_LABEL[r]}
        </option>
      ))}
    </select>
  );
}
