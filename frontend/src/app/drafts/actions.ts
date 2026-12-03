"use server";

import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";
import type {
  AutoSend,
  BatchKind,
  BatchResult,
  BatchStatus,
  ContactHistory,
  Draft,
  DraftKind,
  DraftPreview,
  InterestRecord,
  MaterialsApprovalResult,
} from "@/lib/b/types";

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
// 승인·발송·자동 발송은 본부장만, 수정·재생성·생성은 영업팀장을 제외한 모두.
const DENIED = { ok: false, message: "이 권한으로는 할 수 없습니다." } as const;
const isHead = async () => (await getRole()) === "head";
const canEdit = async () => (await getRole()) !== "sales";

export async function fetchPreview(id: number): Promise<Result<DraftPreview>> {
  return run(() => bFetch<DraftPreview>(`/api/drafts/${id}/preview`));
}

export async function fetchInterest(
  participantId: string,
  eventId: string,
): Promise<Result<InterestRecord>> {
  return run(() =>
    bFetch<InterestRecord>(`/api/interests/${participantId}/${eventId}`),
  );
}

export async function saveDraft(
  id: number,
  subject: string,
  body: string,
): Promise<Result<Draft>> {
  if (!(await canEdit())) return DENIED;
  return run(() =>
    bFetch<Draft>(`/api/drafts/${id}`, { method: "PATCH", body: { subject, body } }),
  );
}

export async function regenerateDraft(id: number): Promise<Result<Draft>> {
  if (!(await canEdit())) return DENIED;
  return run(() => bFetch<Draft>(`/api/drafts/${id}/regenerate`, { method: "POST" }));
}

export async function approveDraft(id: number): Promise<Result<Draft>> {
  if (!(await isHead())) return DENIED;
  return run(() => bFetch<Draft>(`/api/drafts/${id}/approve`, { method: "POST" }));
}

export async function fetchContactHistory(participantId: string): Promise<Result<ContactHistory>> {
  return run(() => bFetch<ContactHistory>(`/api/participants/${participantId}/contact-history`));
}

export async function generateDrafts(input: {
  kind: DraftKind;
  eventId?: string;
  issueDate?: string;
}): Promise<Result<Record<string, number>>> {
  if (!(await canEdit())) return DENIED;
  return run(() =>
    bFetch<Record<string, number>>("/api/drafts/generate", {
      method: "POST",
      body: { kind: input.kind, event_id: input.eventId, issue_date: input.issueDate },
    }),
  );
}

// ---- 감사 메일 운영 ----------------------------------------------------------------------------------------
export async function setMaterialsApproval(
  eventId: string,
  approved: boolean,
): Promise<Result<MaterialsApprovalResult>> {
  if (!(await canEdit())) return DENIED;
  return run(() =>
    bFetch<MaterialsApprovalResult>(`/api/thank-you/${eventId}/materials-approval`, {
      method: "PUT",
      body: { approved, note: "화면에서 기록" },
    }),
  );
}

export async function approveThankYou(
  eventId: string,
  draftIds?: number[],
): Promise<Result<{ approved?: number; needs_individual?: number; not_ready?: number }>> {
  if (!(await isHead())) return DENIED;
  return run(() =>
    bFetch(`/api/thank-you/${eventId}/approve`, {
      method: "POST",
      body: draftIds ? { draft_ids: draftIds } : undefined,
    }),
  );
}

export async function virtualSend(
  eventId: string,
  draftIds?: number[],
): Promise<Result<Record<string, number>>> {
  if (!(await isHead())) return DENIED;
  return run(() =>
    bFetch<Record<string, number>>(`/api/thank-you/${eventId}/virtual-send`, {
      method: "POST",
      body: draftIds ? { draft_ids: draftIds } : undefined,
    }),
  );
}

export async function setAutoSend(
  eventId: string,
  enabled: boolean,
): Promise<Result<AutoSend>> {
  if (!(await isHead())) return DENIED;
  return run(() =>
    bFetch<AutoSend>(`/api/thank-you/${eventId}/auto-send`, {
      method: "PUT",
      body: { enabled },
    }),
  );
}

export async function runAutoSend(): Promise<Result<Record<string, number | string>[]>> {
  if (!(await isHead())) return DENIED;
  return run(() =>
    bFetch<Record<string, number | string>[]>("/api/thank-you/auto-send/run", {
      method: "POST",
    }),
  );
}

// ---- 맞춤 연락·답변 메일·정기 콘텐츠·뉴스레터 운영 ---------------------------------------------------------------
type Scope = { kind: BatchKind; eventId?: string; issueDate?: string };

export async function fetchBatchStatus(scope: Scope): Promise<Result<BatchStatus>> {
  return run(() =>
    bFetch<BatchStatus>("/api/drafts/batch/status", {
      params: { kind: scope.kind, event_id: scope.eventId, issue_date: scope.issueDate },
    }),
  );
}

export async function approveBatch(scope: Scope, draftIds?: number[]): Promise<Result<BatchResult>> {
  if (!(await isHead())) return DENIED;
  return run(() =>
    bFetch<BatchResult>("/api/drafts/approve-batch", {
      method: "POST",
      body: { kind: scope.kind, event_id: scope.eventId, issue_date: scope.issueDate, draft_ids: draftIds },
    }),
  );
}

export async function virtualSendBatch(scope: Scope, draftIds?: number[]): Promise<Result<BatchResult>> {
  if (!(await isHead())) return DENIED;
  return run(() =>
    bFetch<BatchResult>("/api/drafts/virtual-send-batch", {
      method: "POST",
      body: { kind: scope.kind, event_id: scope.eventId, issue_date: scope.issueDate, draft_ids: draftIds },
    }),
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
