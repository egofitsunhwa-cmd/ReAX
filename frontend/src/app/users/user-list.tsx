"use client";

// C(한지원) FR-167 H-12 ① 사용자 목록 · 역할 바꾸기. 인증 방식·사용자 초대(FR-166·169)는 담당이 정해지면 채운다.
import { useState, useTransition } from "react";

import { Badge, button } from "@/components/ds";
import { ROLE_FULL, ROLES, type Role } from "@/lib/b/role";
import { canChangeRole, ROLE_TONE, shortTime, type RoleChange, type UserRow } from "@/lib/c/users";

import { changeRole } from "./actions";

export function UserList({ users, changes, me }: { users: UserRow[]; changes: RoleChange[]; me: string }) {
  const [target, setTarget] = useState<UserRow | null>(null);
  const [done, setDone] = useState<string | null>(null);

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
              <th className="px-5 py-3 font-medium"><span className="sr-only">역할 바꾸기</span></th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.login_id} className="border-b border-ds-line last:border-0">
                <td className="px-5 py-3">
                  <p className="font-medium text-ds-strong">{u.name}{u.login_id === me && <span className="ml-1 text-xs text-ds-muted">(나)</span>}</p>
                  <p className="text-xs text-ds-muted">{u.login_id}</p>
                </td>
                <td className="px-3 py-3"><Badge tone={ROLE_TONE[u.role]}>{ROLE_FULL[u.role]}</Badge></td>
                <td className="px-3 py-3 text-ds-text">{shortTime(u.last_login_at)}</td>
                <td className="px-3 py-3">{u.active ? <Badge tone="brand">활성</Badge> : <Badge>꺼짐</Badge>}</td>
                <td className="px-5 py-3 text-right">
                  {canChangeRole(me, u) && (
                    <button type="button" className={button.text} onClick={() => { setDone(null); setTarget(u); }}>
                      역할 바꾸기
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="border-t border-ds-line px-5 py-3 text-xs text-ds-muted">
          역할을 바꾸면 그 사람은 지금 로그인이 끊기고, 다시 로그인하면 새 역할 화면이 열립니다. 내 역할은 다른 본부장·매니저가 바꿉니다.
        </p>
      </section>
      {done && <p role="status" className="rounded-[10px] bg-ds-brand-50 px-3.5 py-3 text-[13px] text-ds-brand-600">{done}</p>}
      <ChangeLog changes={changes} />
      {target && (
        <RoleDialog
          user={target}
          onClose={() => setTarget(null)}
          onDone={(u) => { setTarget(null); setDone(`${u.name}님의 역할을 ${ROLE_FULL[u.role]}(으)로 바꿨습니다.`); }}
        />
      )}
    </>
  );
}

function RoleDialog({ user, onClose, onDone }: { user: UserRow; onClose: () => void; onDone: (u: UserRow) => void }) {
  const [role, setRole] = useState<Role | "">("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const submit = () =>
    start(async () => {
      const r = await changeRole(user.login_id, role, reason);
      if (r.ok) onDone(r.user);
      else setError(r.message);
    });

  return (
    <>
      <div className="fixed inset-0 z-40 bg-ds-strong/35" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="역할 바꾸기"
        className="fixed top-1/2 left-1/2 z-[41] w-[440px] max-w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 rounded-xl bg-ds-surface shadow-[0_16px_48px_rgba(0,0,0,0.2)]"
      >
        <div className="flex items-center justify-between border-b border-ds-line px-5 py-[18px]">
          <h3 className="text-base font-bold text-ds-strong">역할 바꾸기 · {user.name}</h3>
          <button type="button" onClick={onClose} aria-label="닫기" className="text-[22px] leading-none text-ds-muted">×</button>
        </div>
        <div className="flex flex-col gap-4 px-5 py-4 text-[13px]">
          <p className="text-ds-muted">지금 역할: <Badge tone={ROLE_TONE[user.role]}>{ROLE_FULL[user.role]}</Badge></p>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 font-medium text-ds-strong">새 역할</legend>
            {ROLES.filter((r) => r !== user.role).map((r) => (
              <label key={r} className="flex items-center gap-2">
                <input type="radio" name="role" value={r} checked={role === r} onChange={() => setRole(r)} />
                {ROLE_FULL[r]}
              </label>
            ))}
          </fieldset>
          <label className="flex flex-col gap-1">
            <span className="font-medium text-ds-strong">이유 <span className="font-normal text-ds-muted">(선택, 변경 기록에 남습니다)</span></span>
            <input
              value={reason}
              maxLength={200}
              onChange={(e) => setReason(e.target.value)}
              className="rounded-[10px] border border-ds-line px-3 py-2"
              placeholder="예: 영업팀에서 행사팀으로 이동"
            />
          </label>
          {error && <p role="alert" className="text-ds-danger-500">{error}</p>}
        </div>
        <div className="flex justify-end gap-2 border-t border-ds-line px-5 py-3">
          <button type="button" className={button.secondary} onClick={onClose}>취소</button>
          <button type="button" className={button.primary} disabled={!role || pending} onClick={submit}>
            {pending ? "바꾸는 중…" : "바꾸기"}
          </button>
        </div>
      </div>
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
