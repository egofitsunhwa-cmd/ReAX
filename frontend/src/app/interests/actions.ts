"use server";

import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";
import type { InterestProfile, InterestRecord } from "@/lib/b/types";

type Result<T = null> =
  | { ok: true; data: T }
  | { ok: false; message: string };

async function run<T>(fn: () => Promise<T>): Promise<Result<T>> {
  try {
    return { ok: true, data: await fn() };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("서버 액션 오류", e);
    return { ok: false, message: errorText(e) };
  }
}

/** 영업팀장은 분석 실행·수정·답변 등록을 할 수 없습니다. 백엔드도 같은 규칙으로 검증하지만, 서버 함수는 직접 호출될 수 있어 여기서도 막습니다. */
async function canEdit(): Promise<boolean> {
  return (await getRole()) !== "sales";
}

export async function runAnalysis(
  eventId: string,
): Promise<Result<{ changed: number }>> {
  if (!(await canEdit())) return { ok: false, message: "권한이 없습니다." };
  return run(async () => {
    const a = await bFetch<Record<string, number>>("/api/interests/run", {
      method: "POST",
      params: { event_id: eventId },
    });
    await bFetch("/api/interest-profiles/run", {
      method: "POST",
      params: { event_id: eventId },
    });
    return { changed: (a.updated ?? 0) + (a.created ?? 0) };
  });
}

export async function editInterest(
  participantId: string,
  eventId: string,
  topic: string,
  note: string,
): Promise<Result<InterestRecord>> {
  if (!(await canEdit())) return { ok: false, message: "권한이 없습니다." };
  return run(() =>
    bFetch<InterestRecord>(`/api/interests/${participantId}/${eventId}`, {
      method: "PATCH",
      body: { primary_topic: topic, note: note || undefined },
    }),
  );
}

export async function fetchProfile(
  participantId: string,
): Promise<Result<InterestProfile>> {
  return run(() =>
    bFetch<InterestProfile>(`/api/interest-profiles/${participantId}`),
  );
}

/** 답변을 등록하고, 본부장이면 바로 승인합니다 (승인은 본부장만 가능). */
export async function submitAnswer(input: {
  question: string;
  answerText: string;
  topic: string | null;
  articleId: string | null;
  eventId: string;
}): Promise<Result<{ approved: boolean; refreshed: number; resolved: number }>> {
  if (!(await canEdit())) return { ok: false, message: "권한이 없습니다." };
  return run(async () => {
    const a = await bFetch<{ id: number }>("/api/answers", {
      method: "POST",
      body: {
        question: input.question,
        answer_text: input.answerText,
        topic: input.topic,
        article_id: input.articleId,
        event_id: input.eventId,
      },
    });
    if ((await getRole()) !== "head")
      return { approved: false, refreshed: 0, resolved: 0 };
    const r = await bFetch<{
      refreshed_drafts: number;
      resolved_interests: number;
    }>(`/api/answers/${a.id}/approve`, { method: "POST" });
    return {
      approved: true,
      refreshed: r.refreshed_drafts,
      resolved: r.resolved_interests,
    };
  });
}
