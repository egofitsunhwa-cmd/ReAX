// Figma "O-11 연락 기준" (행사 후속 관리 AX - 화면 설계). C 파트(한지원) — 요구사항 번호는 각 영역 주석에 둔다.
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { getRole } from "@/lib/b/role-server";

import { ContactCriteria } from "./contact-criteria";
import { loadCriteria } from "./data";

export const metadata: Metadata = { title: "연락 기준" };

export default function ContactCriteriaPage() {
  return (
    <Suspense fallback={<Screen />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  const role = await getRole();
  const result = await loadCriteria(role);
  if (!result.ok) {
    return (
      <Screen>
        <p role="alert" className="rounded-[10px] bg-ds-danger-50 px-3.5 py-3 text-sm text-red-700">
          {result.message}
        </p>
      </Screen>
    );
  }
  return (
    <Screen>
      <ContactCriteria data={result.data} role={role} />
    </Screen>
  );
}

function Screen({ children }: { children?: React.ReactNode }) {
  return (
    <AppShell current="연락 기준" breadcrumb="설정 / 연락 기준" eventCount={null}>
      {children}
    </AppShell>
  );
}
