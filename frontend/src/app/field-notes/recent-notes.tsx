"use client";

import { useRouter } from "next/navigation";
import { startTransition, useActionState, useState } from "react";

import { button } from "@/components/ds";

import { editFieldNote } from "./actions";
import type { NoteContext } from "./data";

type RecentNote = NoteContext["recent"][number];

export function RecentNotes({ notes }: { notes: RecentNote[] }) {
  if (notes.length === 0) return <p className="text-sm text-ds-muted">—</p>;
  return (
    <ul className="divide-y divide-ds-line">
      {notes.map((note) => <NoteItem key={`${note.id}:${note.message}`} note={note} />)}
    </ul>
  );
}

function NoteItem({ note }: { note: RecentNote }) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);

  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-ds-strong">{note.name}</p>
          <p className="text-xs text-ds-muted">{note.detail}</p>
        </div>
        {!editing && <button type="button" className={button.text} onClick={() => setEditing(true)}>수정</button>}
      </div>
      {editing ? (
        <NoteEditor
          note={note}
          onCancel={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            router.refresh();
          }}
        />
      ) : <p className="text-sm whitespace-pre-wrap break-words text-ds-strong">{note.message}</p>}
    </li>
  );
}

function NoteEditor({ note, onCancel, onSaved }: { note: RecentNote; onCancel: () => void; onSaved: () => void }) {
  const [error, submit, pending] = useActionState(async (_: string, form: FormData) => {
    try {
      const result = await editFieldNote(note.id, String(form.get("message") ?? ""));
      if (!result.ok) return result.message;
      onSaved();
      return "";
    } catch {
      return "메모를 저장하지 못했습니다.";
    }
  }, "");
  return (
    <form className="flex flex-col gap-2" onSubmit={(event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      startTransition(() => submit(form));
    }}>
      <textarea name="message" aria-label="메모 내용" defaultValue={note.message} required disabled={pending} rows={4} className="w-full rounded-lg border border-ds-line px-3 py-2 text-sm" />
      {error && <p role="alert" className="text-xs text-ds-danger-500">{error}</p>}
      <div className="flex justify-end gap-2">
        <button type="button" className={button.secondary} disabled={pending} onClick={onCancel}>취소</button>
        <button type="submit" className={button.primary + " px-4 py-2"} disabled={pending}>{pending ? "저장 중…" : "저장"}</button>
      </div>
    </form>
  );
}
