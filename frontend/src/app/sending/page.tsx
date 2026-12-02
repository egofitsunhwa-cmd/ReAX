// H-09 발송 일정 (C · 한지원, FR-121·122·123·125 · FR-108·116·119). 백엔드 backend/app/workflows/sending.py
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";

import { loadSending } from "./data";
import { SendingBoard } from "./sending-board";

export const metadata: Metadata = { title: "발송 일정" };

export default function SendingPage({ searchParams }: PageProps<"/sending">) {
  return (
    <Suspense fallback={<Screen />}>
      <LoadedScreen searchParams={searchParams} />
    </Suspense>
  );
}

async function LoadedScreen({ searchParams }: { searchParams: PageProps<"/sending">["searchParams"] }) {
  const query = await searchParams;
  const start = typeof query.start === "string" && /^\d{4}-\d{2}-\d{2}$/.test(query.start) ? query.start : undefined;
  const result = await loadSending(start);
  if (!result.ok) {
    return (
      <Screen>
        <p role="alert" className="rounded-[10px] bg-ds-danger-50 px-3.5 py-3 text-sm text-red-700">{result.message}</p>
      </Screen>
    );
  }
  return (
    <Screen>
      <SendingBoard key={result.data.calendar.start} data={result.data} />
    </Screen>
  );
}

function Screen({ children }: { children?: React.ReactNode }) {
  return (
    <AppShell current="발송 일정" breadcrumb="후속 연락 / 발송 일정" eventCount={null}>
      {children}
    </AppShell>
  );
}
