// H-08 승인 큐 (C · 한지원, FR-109~120). 백엔드 backend/app/workflows/, 설명 docs/api/approval-api.md
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";

import { ApprovalQueue } from "./approval-queue";
import { loadQueue } from "./data";

export const metadata: Metadata = { title: "승인 현황" };

export default function ApprovalsPage() {
  return (
    <Suspense fallback={<Screen />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  const result = await loadQueue();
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
      <ApprovalQueue data={result.data} />
    </Screen>
  );
}

function Screen({ children }: { children?: React.ReactNode }) {
  return (
    <AppShell current="승인 현황" breadcrumb="후속 연락 / 승인 현황" eventCount={null}>
      {children}
    </AppShell>
  );
}
