// Figma 노드 12:506 "H-03 데이터 등록"
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { button } from "@/components/ds";
import { getEvents } from "@/lib/api";

import { DataImport } from "./data-import";

export const metadata: Metadata = { title: "데이터 등록" };

export default function ImportPage() {
  return (
    <Suspense fallback={<Screen eventCount={null} />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  const events = await getEvents();
  events.sort((a, b) => a.event_id.localeCompare(b.event_id));

  return (
    <Screen eventCount={events.length}>
      <DataImport
        events={events.map(({ event_id, name }) => ({ event_id, name }))}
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
    <AppShell
      current="데이터 등록"
      breadcrumb="운영 / 데이터 등록"
      eventCount={eventCount}
    >
      <div className="flex items-end gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">데이터 등록</h1>
          <p className="text-xs text-ds-muted">
            명단·설문·발행 글·연락 기록을 올리면 공통 양식으로 표준화합니다
          </p>
        </div>
        <button type="button" className={button.text}>
          표준 양식 다운로드
        </button>
      </div>
      {children}
    </AppShell>
  );
}
