"use server";

import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";
import type { AssigneeRole, NeededAnswer } from "@/lib/c/answers";

type Result<T> = { ok: true; data: T } | { ok: false; message: string };

async function run<T>(fn: () => Promise<T>): Promise<Result<T>> {
  try {
    return { ok: true, data: await fn() };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("서버 액션 오류", e);
    return { ok: false, message: errorText(e) };
  }
}

// 서버 함수는 직접 POST 로도 호출될 수 있으므로 권한을 여기서도 확인합니다 (백엔드가 최종 검증).
const DENIED = { ok: false, message: "담당 지정은 본부장만 할 수 있습니다." } as const;

/** FR-199 매니저가 못 쓰는 답의 담당을 본부장이 지정한다. 다시 지정하면 바뀐다. */
export async function assignAnswer(
  draftId: number,
  role: AssigneeRole,
  name: string,
  note: string,
): Promise<Result<NeededAnswer>> {
  if ((await getRole()) !== "head") return DENIED;
  return run(() =>
    bFetch<NeededAnswer>("/api/consent/answer-assignments", {
      method: "PUT",
      body: { draft_id: draftId, assignee_role: role, assignee_name: name.trim() || null, note: note.trim() || null },
    }),
  );
}

/**
 * 영업팀장이 지정받은 질문의 답을 이 화면에서 바로 쓴다 (FR-197·199).
 * 영업팀장은 메일 초안 화면에 못 들어가므로 여기서 답변 모음(/api/answers)에 저장하고, 본부장이 승인하면 목록에서 빠진다.
 */
export async function writeAnswer(question: string, eventId: string | null, answerText: string): Promise<Result<{ id: number }>> {
  if ((await getRole()) !== "sales") return { ok: false, message: "이 화면에서 답을 쓰는 것은 영업팀장만 할 수 있습니다." };
  if (!answerText.trim()) return { ok: false, message: "답을 적어 주십시오." };
  return run(() =>
    bFetch<{ id: number }>("/api/answers", {
      method: "POST",
      body: { question, answer_text: answerText.trim(), event_id: eventId },
    }),
  );
}

/** 지정을 풀면 다시 운영 매니저가 담당이다. */
export async function unassignAnswer(draftId: number): Promise<Result<null>> {
  if ((await getRole()) !== "head") return DENIED;
  return run(() => bFetch<null>(`/api/consent/answer-assignments/${draftId}`, { method: "DELETE" }));
}
