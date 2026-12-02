import type { Metadata } from "next";
import { Suspense } from "react";

import { ROLE_FULL, ROLES } from "@/lib/b/role";
import { safeNext } from "@/lib/b/session-core";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "로그인" };

export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-ds-canvas px-4">
      <section className="flex w-full max-w-[380px] flex-col gap-6 rounded-xl border border-ds-line bg-ds-surface p-8">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <span className="flex size-7 items-center justify-center rounded-lg bg-ds-brand-500 text-sm font-bold text-white">R</span>
            <span className="text-xl font-bold text-ds-strong">ReAX</span>
          </div>
          <h1 className="mt-3 text-lg font-bold text-ds-strong">행사 후속 관리 로그인</h1>
          <p className="text-xs text-ds-muted">
            {ROLES.map((r) => ROLE_FULL[r]).join(" · ")} 계정으로 로그인합니다
          </p>
        </div>
        <Suspense>
          <Form searchParams={searchParams} />
        </Suspense>
        <p className="text-xs text-ds-muted">가상 발송 모드 · 실제 메일은 발송되지 않습니다</p>
      </section>
    </main>
  );
}

async function Form({ searchParams }: { searchParams: PageProps<"/login">["searchParams"] }) {
  const q = await searchParams;
  const next = typeof q.next === "string" ? safeNext(q.next) : "/";
  return <LoginForm next={next} expired={q.expired === "1"} />;
}
