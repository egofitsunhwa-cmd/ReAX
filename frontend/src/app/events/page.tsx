// Figma 노드 12:232 "H-02 행사 관리"
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { getEvents } from "@/lib/api";

import { EventManagement } from "./event-management";

export const metadata: Metadata = { title: "행사 관리" };

export default function EventsPage() {
  return (
    <Suspense fallback={<Screen eventCount={null} />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  const events = await getEvents();
  // 디자인의 목록 순서(행사 ID 오름차순)
  events.sort((a, b) => a.event_id.localeCompare(b.event_id));

  return (
    <Screen eventCount={events.length}>
      <EventManagement events={events} />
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
    <AppShell
      current="행사 관리"
      breadcrumb="운영 / 행사 관리"
      eventCount={eventCount}
    >
      <div className="flex items-end gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">행사 관리</h1>
          <p className="text-xs text-ds-muted">
            행사를 등록하면 같은 후속 관리 과정이 자동으로 적용됩니다
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            className="rounded-[10px] border border-ds-line bg-ds-surface px-4 py-2 text-sm font-medium"
          >
            엑셀 내보내기
          </button>
          <button
            type="button"
            className="rounded-[10px] bg-ds-brand-500 px-4 py-2 text-sm font-medium text-white"
          >
            + 행사 등록
          </button>
        </div>
      </div>
      {children}
    </AppShell>
  );
}
