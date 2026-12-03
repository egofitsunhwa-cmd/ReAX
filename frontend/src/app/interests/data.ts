import { ApiError, bFetch, errorText } from "@/lib/b/api";
import type {
  AiStatus,
  Answer,
  Article,
  EventInfo,
  InterestRecord,
  PendingProfile,
  Unmet,
} from "@/lib/b/types";

export type InterestsData = {
  records: InterestRecord[];
  events: EventInfo[];
  /** 행사별 실제 참석자 아이디 (참석자 수·표 집계의 기준) */
  attendees: Record<string, string[]>;
  articles: Article[];
  unmet: Unmet | null;
  pending: PendingProfile[];
  answers: Answer[];
  ai?: AiStatus | null;
};

export type InterestsResult =
  | { ok: true; data: InterestsData }
  | { ok: false; message: string };

/** 관심사·콘텐츠 화면에 필요한 데이터를 한 번에 읽습니다. 권한이 없으면(403) 안내 문장을 돌려줍니다. */
export async function loadInterests(): Promise<InterestsResult> {
  try {
    const records = await bFetch<InterestRecord[]>("/api/interests");
    const ids = [...new Set(records.map((r) => r.event_id))].sort();
    const ai = await bFetch<AiStatus>("/api/ai/status").catch(() => null);
    const [events, attendeeLists, articles, unmet, pending, answers] =
      await Promise.all([
        Promise.all(ids.map((id) => bFetch<EventInfo>(`/api/events/${id}`))),
        Promise.all(
          ids.map((id) =>
            bFetch<{ participant_id: string }[]>(
              `/api/events/${id}/attendees`,
            ).catch(() => []),
          ),
        ),
        bFetch<Article[]>("/api/content/articles", {
          params: { include_needs_check: true },
        }),
        bFetch<Unmet>("/api/interests/unmet"),
        bFetch<PendingProfile[]>("/api/interest-profiles/pending"),
        bFetch<Answer[]>("/api/answers"),
      ]);
    return {
      ok: true,
      data: {
        records,
        events,
        attendees: Object.fromEntries(
          ids.map((id, i) => [id, attendeeLists[i].map((a) => a.participant_id)]),
        ),
        articles,
        unmet,
        pending,
        answers,
        ai,
      },
    };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("관심사 화면 데이터 오류", e);
    return { ok: false, message: errorText(e) };
  }
}
