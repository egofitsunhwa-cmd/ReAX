// 서버 전용: 대시보드에 보일 값을 API 응답에서 계산합니다.
import { type EventDetail, get, getEvents } from "@/lib/api";

import { getCandidates, getParticipants } from "./participants/data";

export type Dashboard = {
  events: EventDetail[];
  attended: number;
  /** 현재 수신 동의 비율(%). 동의 기록이 없는 참가자는 확인 필요로 셉니다. */
  consent: { opted_in: number; unknown: number; opted_out: number };
  exceptions: {
    /** null: 동일인 후보를 조회할 권한이 설정되지 않음 */
    duplicate: number | null;
    unlinked: number;
    contact: number;
  };
  /** `YYYY.MM.DD` (Asia/Seoul) */
  today: string;
};

export async function loadDashboard(): Promise<Dashboard> {
  const [events, people, candidates, contact, unlinked] = await Promise.all([
    getEvents(),
    getParticipants(),
    getCandidates(),
    get<unknown[]>("/api/surveys/contact-check"),
    get<unknown[]>("/api/surveys/unlinked"),
  ]);
  events.sort((a, b) => a.event_id.localeCompare(b.event_id));

  const count = (status: string | null) =>
    people.filter((person) =>
      status === null
        ? person.current_consent === null || person.current_consent === "unknown"
        : person.current_consent === status,
    ).length;
  const percent = (value: number) =>
    people.length ? Math.round((value / people.length) * 100) : 0;

  return {
    events,
    attended: events.reduce((sum, event) => sum + event.attended, 0),
    consent: {
      opted_in: percent(count("opted_in")),
      unknown: percent(count(null)),
      opted_out: percent(count("opted_out")),
    },
    exceptions: {
      // 참가자 화면의 탭과 같게 후보 쌍이 아니라 참가자 수로 셉니다.
      duplicate:
        candidates === null
          ? null
          : new Set(
              candidates.flatMap((pair) =>
                pair.participants.map((p) => p.participant_id),
              ),
            ).size,
      unlinked: unlinked.length,
      contact: contact.length,
    },
    today: seoulDate(new Date()),
  };
}

/** `YYYY.MM.DD` (Asia/Seoul) */
function seoulDate(date: Date) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-US", {
      timeZone: "Asia/Seoul",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    })
      .formatToParts(date)
      .map((part) => [part.type, part.value]),
  );
  return `${parts.year}.${parts.month}.${parts.day}`;
}
