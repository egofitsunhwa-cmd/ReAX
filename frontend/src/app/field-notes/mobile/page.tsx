// Figma 노드 15:1313 "H-13 현장 메모 (모바일)"
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Badge } from "@/components/ds";

import { loadNoteContext } from "../data";
import { EventPicker } from "../event-picker";
import { NoteForm } from "../note-form";
import { RecentNotes } from "../recent-notes";

export const metadata: Metadata = { title: "현장 메모" };

export default function MobileFieldNotesPage({
  searchParams,
}: PageProps<"/field-notes/mobile">) {
  return (
    <div className="mx-auto min-h-screen max-w-[480px] bg-ds-canvas leading-[1.21] text-ds-text">
      <header className="flex h-14 items-center justify-between border-b border-ds-line bg-ds-surface px-4">
        <Link href="/" className="flex items-center gap-2">
          <span className="flex size-7 items-center justify-center rounded-lg bg-ds-brand-500 text-[15px] font-bold text-white">
            R
          </span>
          <span className="text-xl font-bold text-ds-strong">ReAX</span>
        </Link>
        <Badge>본부장</Badge>
      </header>
      <Suspense
        fallback={<p className="p-4 text-sm text-ds-muted">불러오는 중…</p>}
      >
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
    </div>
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
    return <p className="p-4 text-sm text-ds-muted">등록된 행사가 없습니다.</p>;
  }

  return (
    <div className="flex flex-col gap-3.5 p-4">
      <div className="flex flex-col gap-0.5">
        <h1 className="text-lg font-bold text-ds-strong">현장 메모</h1>
        <EventPicker
          variant="mobile"
          events={context.events}
          value={context.event.event_id}
          basePath="/field-notes/mobile"
        />
      </div>

      {/* 행사나 참가자가 바뀌면 입력 중인 내용을 비우도록 key를 바꿉니다. */}
      <NoteForm
        key={`${context.event.event_id}:${context.selectedId}`}
        eventId={context.event.event_id}
        participants={context.participants}
        selectedId={context.selectedId}
      />

      <p className="text-xs font-medium text-ds-muted">최근 메모 · 작성 이력</p>
      <RecentNotes notes={context.recent} />
    </div>
  );
}
