// Figma 노드 12:713 "H-04 참가자"
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { getEvents } from "@/lib/api";
import { getRole } from "@/lib/b/role-server";
import { INITIAL_FILTERS } from "@/lib/participants";

import { loadParticipantPage } from "./data";
import { Participants } from "./participants";

export const metadata: Metadata = { title: "참가자" };

export default function ParticipantsPage() {
  return (
    <Suspense fallback={<Screen eventCount={null} />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  const [events, initial, role] = await Promise.all([
    getEvents(),
    loadParticipantPage(INITIAL_FILTERS),
    getRole(),
  ]);
  events.sort((a, b) => a.event_id.localeCompare(b.event_id));

  return (
    <Screen eventCount={events.length}>
      <Participants
        canManage={role !== "sales"} // C(한지원): 영업팀장에게 내보내기·수동 병합 숨김 (플로우 점검 12-03, 이예림 확인 필요)
        events={events.map(({ event_id, name }) => ({ event_id, name }))}
        initial={initial}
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
      current="참가자"
      breadcrumb="참가자 / 참가자 목록"
      eventCount={eventCount}
    >
      {children}
    </AppShell>
  );
}
