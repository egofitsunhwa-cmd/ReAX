// H-08 승인 큐 (C · 한지원, FR-109~120). 백엔드 backend/app/workflows/, 설명 docs/api/approval-api.md
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";

import { ApprovalQueue } from "./approval-queue";
import { loadQueue } from "./data";
import { isTab } from "./tabs";

export const metadata: Metadata = { title: "승인 현황" };

// ?tab=rejected (알림에서 '반려된 메일'로 올 때) · ?mine=1 (운영 매니저: 내가 요청한 것만)
export default function ApprovalsPage({ searchParams }: PageProps<"/approvals">) {
  return (
    <Suspense fallback={<Screen />}>
      <LoadedScreen searchParams={searchParams} />
    </Suspense>
  );
}

async function LoadedScreen({ searchParams }: { searchParams: PageProps<"/approvals">["searchParams"] }) {
  const query = await searchParams;
  const tab = typeof query.tab === "string" && isTab(query.tab) ? query.tab : "all";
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
      <ApprovalQueue key={`${tab}|${query.mine ?? ""}`} data={result.data} initialTab={tab} initialMine={query.mine === "1"} />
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
