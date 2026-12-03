// Figma 노드 20:1607 "O-07 메일 초안"
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { getRole } from "@/lib/b/role-server";

import { loadDrafts } from "./data";
import { MailDrafts } from "./mail-drafts";

export const metadata: Metadata = { title: "메일 초안" };

export default function DraftsPage({ searchParams }: PageProps<"/drafts">) {
  return (
    <Suspense fallback={<Screen eventCount={null} />}>
      <LoadedScreen searchParams={searchParams} />
    </Suspense>
  );
}

async function LoadedScreen({
  searchParams,
}: {
  searchParams: PageProps<"/drafts">["searchParams"];
}) {
  const query = await searchParams;
  const event = typeof query.event === "string" ? query.event : undefined;
  const pick = (k: string) => (typeof query[k] === "string" ? (query[k] as string) : undefined);
  const focus = { tab: pick("tab"), draftId: pick("draft"), issue: pick("issue") };   // 검색 결과에서 바로 열기
  const [result, role] = await Promise.all([loadDrafts(event), getRole()]);
  if (!result.ok) {
    return (
      <Screen eventCount={null}>
        <p role="alert" className="rounded-[10px] bg-ds-danger-50 px-3.5 py-3 text-sm text-red-700">
          {result.message}
        </p>
      </Screen>
    );
  }
  return (
    <Screen eventCount={result.data.monitor.length}>
      <MailDrafts
        key={`${result.data.eventId}:${focus.tab ?? ""}:${focus.draftId ?? ""}`}
        focus={focus}
        data={result.data}
        canEdit={role !== "sales"}
        isHead={role === "head"}
      />
    </Screen>
  );
}

function Screen({
  eventCount,
  children,
}: {
  eventCount: number | null;
  children?: React.ReactNode;
}) {
  return (
    <AppShell current="메일 초안" breadcrumb="후속 연락 / 메일 초안" eventCount={eventCount}>
      {children}
    </AppShell>
  );
}
