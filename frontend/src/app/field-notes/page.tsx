// 웹 화면. Figma에는 모바일(H-13)만 있어, 같은 입력칸과 문구를 웹 레이아웃에 맞춰 배치했습니다.
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";

import { loadNoteContext } from "./data";
import { EventPicker } from "./event-picker";
import { NoteForm } from "./note-form";
import { RecentNotes } from "./recent-notes";

export const metadata: Metadata = { title: "현장 메모" };

export default function FieldNotesPage({
  searchParams,
}: PageProps<"/field-notes">) {
  return (
    <Suspense fallback={<Screen eventCount={null} />}>
      {searchParams.then((query) => (
        <LoadedScreen
          event={typeof query.event === "string" ? query.event : undefined}
          participant={
            typeof query.participant === "string"
              ? query.participant
              : undefined
          }
        />
      ))}
    </Suspense>
  );
}

async function LoadedScreen({
  event,
  participant,
}: {
  event?: string;
  participant?: string;
}) {
  const context = await loadNoteContext(event, participant);
  if (context === null) {
    return (
      <Screen eventCount={0}>
        <p className="text-sm text-ds-muted">등록된 행사가 없습니다.</p>
      </Screen>
    );
  }

  return (
    <Screen
      eventCount={context.eventCount}
      subtitle={`${context.event.name} · ${context.eventDate}`}
    >
      <div className="flex items-start gap-4">
        <section className="flex w-[560px] shrink-0 flex-col gap-3.5 rounded-xl border border-ds-line bg-ds-surface p-5">
          <h2 className="text-base font-bold text-ds-strong">메모 작성</h2>
          <EventPicker
            variant="web"
            events={context.events}
            value={context.event.event_id}
            basePath="/field-notes"
          />
          {/* 행사나 참가자가 바뀌면 입력 중인 내용을 비우도록 key를 바꿉니다. */}
          <NoteForm
            key={`${context.event.event_id}:${context.selectedId}`}
            variant="web"
            eventId={context.event.event_id}
            participants={context.participants}
            selectedId={context.selectedId}
          />
        </section>
        <section className="flex min-w-0 flex-1 flex-col gap-2 rounded-xl border border-ds-line bg-ds-surface p-5">
          <h2 className="text-base font-bold text-ds-strong">
            최근 메모 · 작성 이력
          </h2>
          <RecentNotes notes={context.recent} />
        </section>
      </div>
    </Screen>
  );
}

function Screen({
  eventCount,
  subtitle,
  children,
}: {
  eventCount: number | null;
  subtitle?: string;
  children?: React.ReactNode;
}) {
  return (
    <AppShell
      current="현장 메모"
      breadcrumb="참가자 / 현장 메모"
      eventCount={eventCount}
    >
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-bold text-ds-strong">현장 메모</h1>
        <p className="text-xs text-ds-muted">{subtitle ?? "—"}</p>
      </div>
      {children}
    </AppShell>
  );
}
