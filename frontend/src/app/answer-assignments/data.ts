import { ApiError, bFetch, errorText } from "@/lib/b/api";
import type { NeededAnswer } from "@/lib/c/answers";

export type AnswerNeededResult = { ok: true; rows: NeededAnswer[] } | { ok: false; message: string };

/** 답이 필요한 답변 메일. 영업팀장은 백엔드가 자기에게 지정된 것만, 질문만 내려 준다. */
export async function loadAnswerNeeded(): Promise<AnswerNeededResult> {
  try {
    return { ok: true, rows: await bFetch<NeededAnswer[]>("/api/consent/answer-needed") };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("답변 담당 조회 오류", e);
    return { ok: false, message: errorText(e) };
  }
}
