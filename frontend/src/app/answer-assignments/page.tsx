// 답변 담당 (FR-199). 이 화면은 피그마에 전용 프레임이 없어 O-10·O-11 의 팀 디자인(카드·표·칩·팝업)을 따른다. C 파트(한지원)
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { getRole } from "@/lib/b/role-server";

import { AnswerAssignments } from "./answer-assignments";
import { loadAnswerNeeded } from "./data";

export const metadata: Metadata = { title: "답변 담당" };

export default function AnswerAssignmentsPage() {
  return (
    <Suspense fallback={<Screen />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  const role = await getRole();
  const result = await loadAnswerNeeded();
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
      <AnswerAssignments rows={result.rows} role={role} />
    </Screen>
  );
}

function Screen({ children }: { children?: React.ReactNode }) {
  return (
    <AppShell current="답변 담당" breadcrumb="후속 연락 / 답변 담당" eventCount={null}>
      {children}
    </AppShell>
  );
}
