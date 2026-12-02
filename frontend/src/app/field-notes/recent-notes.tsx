// Figma 노드 15:1354·15:1355 "최근 메모 · 작성 이력"
import { Badge } from "@/components/ds";

import type { NoteContext } from "./data";

export function RecentNotes({ notes }: { notes: NoteContext["recent"] }) {
  if (notes.length === 0) return <p className="text-sm text-ds-muted">—</p>;
  return (
    <ul>
      {notes.map((note) => (
        <li
          key={note.id}
          title={note.message}
          className="flex items-center gap-3 border-b border-ds-line py-2.5"
        >
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <p className="truncate text-sm font-medium text-ds-strong">
              {note.name}
            </p>
            <p className="truncate text-xs text-ds-muted">{note.detail}</p>
          </div>
          <Badge>메모</Badge>
        </li>
      ))}
    </ul>
  );
}
