"use server";

import { postJson } from "@/lib/api";
import { bFetch, errorText } from "@/lib/b/api";
import { getToken } from "@/lib/b/role-server";

export type NoteInput = {
  eventId: string;
  participantId: string;
  conversation: string;
  question: string;
  assignee: string;
  due: string;
};

export type SaveResult = { ok: true } | { ok: false; message: string };

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const DUE = /^(0?[1-9]|1[0-2])\.(0?[1-9]|[12]\d|3[01])$/;

export async function saveFieldNote(input: NoteInput): Promise<SaveResult> {
  const text = (value: unknown) =>
    typeof value === "string" ? value.trim() : "";
  const conversation = text(input.conversation);
  const question = text(input.question);
  const assignee = text(input.assignee);
  const due = text(input.due);

  if (!UUID.test(text(input.participantId)) || !text(input.eventId)) {
    return { ok: false, message: "참가자를 선택해 주세요." };
  }
  if (!conversation && !question) {
    return { ok: false, message: "대화 내용이나 현장 질문을 입력해 주세요." };
  }
  // 약속은 담당자와 기한을 함께 적어야 합니다.
  if (Boolean(assignee) !== Boolean(due)) {
    return {
      ok: false,
      message: "약속은 담당자와 기한을 모두 입력해 주세요.",
    };
  }
  if (due && !DUE.test(due)) {
    return { ok: false, message: "기한은 12.03처럼 월.일로 입력해 주세요." };
  }

  // 로그인한 사용자의 토큰으로 작성자가 기록됩니다. 로그인 전 방식(로컬 토큰)도 계속 인정.
  const token = (await getToken()) ?? process.env.REAX_LOCAL_NOTE_TOKEN;
  if (!token) {
    return { ok: false, message: "현장 메모 작성 권한이 설정되지 않았습니다." };
  }

  const message = [
    conversation && `대화 내용: ${conversation}`,
    question && `현장 질문: ${question}`,
  ]
    .filter(Boolean)
    .join("\n");
  const commitment = assignee ? `담당자 ${assignee} · 기한 ${due}` : null;

  try {
    const { status, data } = await postJson(
      `/api/events/${encodeURIComponent(input.eventId)}/participants/${input.participantId}/notes`,
      { message, commitment },
      token,
    );
    if (status === 201) return { ok: true };
    if (status === 404) {
      return { ok: false, message: "이 행사에 등록된 참가자가 아닙니다." };
    }
    return {
      ok: false,
      message:
        typeof data?.detail === "string"
          ? data.detail
          : `메모를 저장하지 못했습니다. (${status})`,
    };
  } catch {
    return { ok: false, message: "백엔드 API 서버에 연결할 수 없습니다." };
  }
}

export async function editFieldNote(id: string, message: string): Promise<SaveResult> {
  if (!UUID.test(id) || !message.trim()) {
    return { ok: false, message: "메모 내용을 입력해 주세요." };
  }
  try {
    await bFetch(`/api/field-notes/${id}`, { method: "PUT", body: { message } });
    return { ok: true };
  } catch (error) {
    return { ok: false, message: errorText(error) };
  }
}
