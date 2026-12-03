// Figma 노드 12:232 "H-02 행사 관리"
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { getEvents } from "@/lib/api";
import { getAsOf } from "@/lib/as-of";
import { getRole } from "@/lib/b/role-server";

import { loadThankYouSummary } from "../thank-you-summary";

import { EventManagement, type FollowUpStage } from "./event-management";
import { EventRegistration } from "./event-registration";

export const metadata: Metadata = { title: "행사 관리" };

export default function EventsPage() {
  return (
    <Suspense fallback={<Screen eventCount={null} />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  const [events, thankYou, role, today] = await Promise.all([getEvents(), loadThankYouSummary(), getRole(), getAsOf()]);
  const summaries = new Map(
    thankYou.ok ? thankYou.data.events.map((event) => [event.event_id, event] as const) : [],
  );
  // 시연 기준일의 지금 시각 (기준일 날짜 + 현재 서울 시각)
  const clock = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" }).format(new Date());
  const now = new Date(`${today}T${clock}+09:00`);
  const followUpStages = Object.fromEntries(events.map(({ event_id, event_date }) => {
    const summary = summaries.get(event_id);
    const draftDeadline = Date.parse(`${event_date}T09:00:00+09:00`) + 86_400_000;
    let stage: FollowUpStage = "완료";
    if (event_date >= today) stage = "예정";
    else if (summary?.past_sent_on || (summary && summary.target > 0 && summary.unsent === 0)) stage = "발송 완료";
    else if (summary && summary.target > 0 && summary.missing === summary.target && now.getTime() >= draftDeadline) stage = "초안 미생성";
    return [event_id, stage] as const;
  }));
  // 디자인의 목록 순서(행사 ID 오름차순)
  events.sort((a, b) => a.event_id.localeCompare(b.event_id));

  return (
    <Screen eventCount={events.length} canRegister={role === "head" || role === "ops"}>
      <EventManagement events={events} followUpStages={followUpStages} />
    </Screen>
  );
}

function Screen({
  eventCount,
  canRegister = false,
  children,
}: {
  eventCount: number | null;
  canRegister?: boolean;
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
        {canRegister && <EventRegistration />}
      </div>
      {children}
    </AppShell>
  );
}
