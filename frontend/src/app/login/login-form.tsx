"use client";

import { useActionState } from "react";

import { button } from "@/components/ds";

import { login, type LoginState } from "./actions";

const input =
  "h-10 w-full rounded-[10px] border border-ds-line bg-ds-surface px-3 text-sm text-ds-strong placeholder:text-ds-muted focus:outline-2 focus:outline-ds-brand-500";

export function LoginForm({ next, expired }: { next: string; expired: boolean }) {
  const [state, action, pending] = useActionState<LoginState, FormData>(login, null);
  return (
    <form action={action} className="flex flex-col gap-4" aria-label="로그인">
      <input type="hidden" name="next" value={next} />
      {expired && !state && (
        <p role="status" className="rounded-lg bg-ds-warn-50 px-3 py-2 text-xs text-ds-warn-600">
          로그인이 만료되었습니다. 다시 로그인해 주십시오.
        </p>
      )}
      <label className="flex flex-col gap-1.5 text-xs font-medium text-ds-text">
        아이디
        <input name="login_id" autoComplete="username" autoFocus required className={input} placeholder="예: head.kim" />
      </label>
      <label className="flex flex-col gap-1.5 text-xs font-medium text-ds-text">
        비밀번호
        <input name="password" type="password" autoComplete="current-password" required className={input} />
      </label>
      {state?.error && (
        <p role="alert" className="rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">
          {state.error}
        </p>
      )}
      <button type="submit" disabled={pending} className={`${button.primary} h-10`}>
        {pending ? "확인하는 중…" : "로그인"}
      </button>
    </form>
  );
}
