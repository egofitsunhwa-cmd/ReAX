// 서버 전용: 현장 메모 화면에 필요한 행사·참가자·최근 메모를 모읍니다.
import { type EventDetail, get, getEvents } from "@/lib/api";

import { getParticipants } from "../participants/data";

export type NoteContext = {
  event: EventDetail;
  eventCount: number;
  /** 행사 선택 목록(최근 행사 순) */
  events: { id: string; label: string }[];
  /** `MM.DD` */
  eventDate: string;
  participants: { id: string; label: string }[];
  /** 주소로 지정해 미리 고른 참가자 */
  selectedId: string;
  recent: {
    id: string;
    name: string;
    detail: string;
    message: string;
  }[];
};

type RecentNote = {
  note_id: string;
  participant_name: string;
  author_id: string;
  recorded_at: string;
  message: string;
};

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

const seoul = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Seoul",
  dateStyle: "short",
  timeStyle: "short",
});

/** 행사를 직접 지정하지 않으면 참가자의 최근 행사, 그것도 없으면 가장 최근 행사를 씁니다. */
export async function loadNoteContext(
  eventParam?: string,
  participantParam?: string,
): Promise<NoteContext | null> {
  const [events, people, recent] = await Promise.all([
    getEvents(),
    getParticipants(),
    get<RecentNote[]>("/api/field-notes/recent?limit=5"),
  ]);
  if (events.length === 0) return null;
  events.sort(
    (a, b) =>
      b.event_date.localeCompare(a.event_date) ||
      a.event_id.localeCompare(b.event_id),
  );

  const picked =
    participantParam && UUID.test(participantParam)
      ? people.find((p) => p.participant_id === participantParam)
      : undefined;
  // 참가자의 행사 이력은 최근 행사 순서입니다.
  const pickedEvent =
    picked?.participations.find((p) => p.attendance_status === "attended") ??
    picked?.participations[0];
  const event =
    events.find((e) => e.event_id === eventParam) ??
    events.find((e) => e.event_id === pickedEvent?.event_id) ??
    events[0];

  const selected =
    picked?.participations.some((p) => p.event_id === event.event_id)
      ? picked.participant_id
      : "";
  const participants = people
    .filter((person) =>
      person.participations.some(
        (p) =>
          p.event_id === event.event_id &&
          (p.attendance_status === "attended" ||
            person.participant_id === selected),
      ),
    )
    .sort((a, b) => a.name.localeCompare(b.name, "ko"))
    .map((person) => ({
      id: person.participant_id,
      label: [
        person.name,
        [person.company_name_normalized, person.job_title]
          .filter(Boolean)
          .join(" "),
      ]
        .filter(Boolean)
        .join(" · "),
    }));

  return {
    event,
    eventCount: events.length,
    events: events.map((e) => ({
      id: e.event_id,
      label: `${e.name} · ${e.event_date.slice(5).replace("-", ".")}`,
    })),
    eventDate: event.event_date.slice(5).replace("-", "."),
    participants,
    selectedId: selected,
    recent: recent.map((note) => {
      const at = seoul.format(new Date(note.recorded_at));
      return {
        id: note.note_id,
        name: note.participant_name,
        detail: `${at.slice(5, 10).replace("-", ".")} ${at.slice(11)} · ${note.author_id}`,
        message: note.message,
      };
    }),
  };
}
