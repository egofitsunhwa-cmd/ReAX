import { ApiError, bFetch, errorText } from "@/lib/b/api";
import type {
  Answer,
  Draft,
  EventInfo,
  InterestRecord,
  ThankYouMonitor,
} from "@/lib/b/types";

export type DraftsData = {
  eventId: string;
  monitor: ThankYouMonitor[];
  event: EventInfo | null;
  /** 선택한 행사의 신청자(관심사 분석 대상) */
  people: InterestRecord[];
  /** 모든 행사의 분석 결과 (답변이 필요한 질문 모음) */
  records: InterestRecord[];
  /** 답변 모음 */
  answers: Answer[];
  /** 선택한 행사의 실제 참석자 아이디 */
  attended: string[];
  /** 참가자 아이디 → 이름. 이메일은 서버에서 걸러 클라이언트로 보내지 않습니다. */
  names: Record<string, string>;
  thankYou: Draft[];
  custom: Draft[];
  /** 선택한 행사의 답변 메일(수신 미동의 질문자) */
  answer: Draft[];
  /** 모든 회차의 정기 콘텐츠 */
  regular: Draft[];
  /** 모든 회차의 뉴스레터 */
  newsletter: Draft[];
};

export type DraftsResult =
  | { ok: true; data: DraftsData }
  | { ok: false; message: string };

type Attendee = { participant_id: string; name?: string };

/** 메일 초안 화면에 필요한 데이터. eventId 가 없으면 첫 행사. */
export async function loadDrafts(eventId?: string): Promise<DraftsResult> {
  try {
    const monitor = await bFetch<ThankYouMonitor[]>("/api/thank-you/monitor");
    const ev =
      eventId && monitor.some((m) => m.event_id === eventId)
        ? eventId
        : (monitor[0]?.event_id ?? "");
    const [records, attendeeLists, event, thankYou, custom, answer, regular, newsletter, answers, everyone] =
      await Promise.all([
        bFetch<InterestRecord[]>("/api/interests"),
        Promise.all(
          monitor.map((m) =>
            bFetch<Attendee[]>(`/api/events/${m.event_id}/attendees`).catch(
              () => [] as Attendee[],
            ),
          ),
        ),
        ev ? bFetch<EventInfo>(`/api/events/${ev}`) : Promise.resolve(null),
        ev
          ? bFetch<Draft[]>("/api/drafts", {
              params: { kind: "thank_you", event_id: ev },
            })
          : Promise.resolve([] as Draft[]),
        ev
          ? bFetch<Draft[]>("/api/drafts", {
              params: { kind: "custom", event_id: ev },
            })
          : Promise.resolve([] as Draft[]),
        ev
          ? bFetch<Draft[]>("/api/drafts", {
              params: { kind: "answer", event_id: ev },
            })
          : Promise.resolve([] as Draft[]),
        bFetch<Draft[]>("/api/drafts", { params: { kind: "regular" } }),
        bFetch<Draft[]>("/api/drafts", { params: { kind: "newsletter" } }),
        bFetch<Answer[]>("/api/answers").catch(() => [] as Answer[]),
        // 정기 콘텐츠·뉴스레터는 불참한 동의자에게도 가므로 참석자 목록 밖의 이름도 필요하다 (이름만 쓴다)
        bFetch<Attendee[]>("/api/participants").catch(() => [] as Attendee[]),
      ]);
    const names: Record<string, string> = {};
    for (const a of [...everyone, ...attendeeLists.flat()]) if (a.name) names[a.participant_id] = a.name;
    const idx = monitor.findIndex((m) => m.event_id === ev);
    return {
      ok: true,
      data: {
        eventId: ev,
        monitor,
        event,
        people: records.filter((r) => r.event_id === ev),
        records,
        answers,
        attended: (idx >= 0 ? attendeeLists[idx] : []).map((a) => a.participant_id),
        names,
        thankYou,
        custom,
        answer,
        regular,
        newsletter,
      },
    };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("메일 초안 데이터 오류", e);
    return { ok: false, message: errorText(e) };
  }
}
