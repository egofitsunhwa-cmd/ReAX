"use server";

// 승인 큐 서버 함수. 누가 무엇을 승인할 수 있는지(본부장 / 맡긴 기간의 매니저 / 영업 진행 중)는 백엔드가 최종 판단한다.
import { ApiError, bFetch, errorText } from "@/lib/b/api";
import { getRole, getToken } from "@/lib/b/role-server";
import type { DraftPreview } from "@/lib/b/types";

import type { Exclusions, GroupPreview, MailKind, Problem } from "./types";

type Result<T> = { ok: true; data: T } | { ok: false; message: string; problems?: Problem[] };

async function run<T>(fn: () => Promise<T>): Promise<Result<T>> {
  try {
    return { ok: true, data: await fn() };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("서버 액션 오류", e);
    return { ok: false, message: errorText(e) };
  }
}

// 영업팀장은 승인 큐를 쓰지 않는다 (권한정책 v0.9 4.1·5.5).
const DENIED = { ok: false, message: "이 권한으로는 할 수 없습니다." } as const;
const isStaff = async () => (await getRole()) !== "sales";

const API_URL = process.env.REAX_API_URL ?? "http://127.0.0.1:8000";

/** 승인 API 는 '하나라도 안 되면 하나도 승인 안 함'일 때 409 로 메일별 이유(problems)를 돌려준다.
 *  팀 bFetch 는 오류 본문을 문장 하나로 줄이므로, 승인 호출만 본문을 그대로 읽는다 (헤더는 bFetch 와 같은 로그인 토큰). */
async function approveCall<T>(path: string, body: unknown): Promise<Result<T>> {
  const token = await getToken();
  if (!token) return { ok: false, message: "로그인이 필요합니다." };
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      cache: "no-store",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    return { ok: false, message: "백엔드 API 서버에 연결할 수 없습니다." };
  }
  const data = await res.json().catch(() => null);
  if (res.ok) return { ok: true, data: data as T };
  const d = data?.detail;
  if (res.status === 401) return { ok: false, message: "로그인이 만료되었습니다. 다시 로그인해 주십시오." };
  if (res.status === 403) return { ok: false, message: typeof d === "string" ? d : "이 권한으로는 승인할 수 없습니다." };
  if (d && typeof d === "object" && "problems" in d) return { ok: false, message: d.message, problems: d.problems };
  return { ok: false, message: typeof d === "string" ? d : "요청을 처리하지 못했습니다." };
}

export async function fetchPreview(draftId: number): Promise<Result<DraftPreview>> {
  if (!(await isStaff())) return DENIED;
  return run(() => bFetch<DraftPreview>(`/api/drafts/${draftId}/preview`));
}

export async function previewGroup(eventId: string | null, kind: MailKind, exclude: number[]): Promise<Result<GroupPreview>> {
  if (!(await isStaff())) return DENIED;
  return run(() =>
    bFetch<GroupPreview>("/api/approvals/approve-group", {
      method: "POST",
      body: { event_id: eventId, kind, exclude_draft_ids: exclude, dry_run: true },
    }),
  );
}

export async function approveGroup(eventId: string | null, kind: MailKind, exclude: number[]): Promise<Result<{ approved: number }>> {
  if (!(await isStaff())) return DENIED;
  return approveCall("/api/approvals/approve-group", { event_id: eventId, kind, exclude_draft_ids: exclude });
}

export async function approveDrafts(draftIds: number[]): Promise<Result<{ approved: number }>> {
  if (!(await isStaff())) return DENIED;
  return approveCall("/api/approvals/approve", { draft_ids: draftIds });
}

/** 보낼 수 없는 메일(이미 보낸 행사의 감사 메일 · 7일 지난 맞춤·답변)을 한 번에 발송 제외로 정리 */
export async function excludeUnsendable(draftIds: number[]): Promise<Result<{ excluded: number }>> {
  if (!(await isStaff())) return DENIED;
  return run(() => bFetch<{ excluded: number }>("/api/approvals/exclude-unsendable", { method: "POST", body: { draft_ids: draftIds } }));
}

export async function rejectDraft(draftId: number, reason: string): Promise<Result<unknown>> {
  if (!(await isStaff())) return DENIED;
  return run(() => bFetch(`/api/approvals/${draftId}/reject`, { method: "POST", body: { reason } }));
}

// ---- 발송 제외 사유 (FR-106): API 는 수신 동의 브랜치(/api/consent/exclusions). 아직 합쳐지지 않았으면 404
// 행사 메일은 event_id, 정기 콘텐츠·뉴스레터는 issue_date(YYYY-MM-DD)로 묻는다.
export async function fetchExclusions(target: { eventId?: string; issueDate?: string }, kind: MailKind): Promise<
  { ok: true; data: Exclusions } | { ok: false; message: string; missing?: boolean }
> {
  if (!(await isStaff())) return DENIED;
  const params = target.eventId ? { event_id: target.eventId, kind } : { issue_date: target.issueDate ?? "", kind };
  try {
    return { ok: true, data: await bFetch<Exclusions>("/api/consent/exclusions", { params }) };
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return { ok: false, message: "", missing: true };
    return { ok: false, message: errorText(e) };
  }
}

// ---- 승인 맡기기 (FR-115·116): 본부장만 정하고 취소한다
const isHead = async () => (await getRole()) === "head";

export async function createDelegation(input: {
  kinds: MailKind[]; startDate: string; endDate: string; includeIndividual: boolean; delegate?: string;
}): Promise<Result<unknown>> {
  if (!(await isHead())) return DENIED;
  return run(() => bFetch("/api/approvals/delegations", {
    method: "POST",
    body: { kinds: input.kinds, start_date: input.startDate, end_date: input.endDate,
      include_individual: input.includeIndividual, delegate: input.delegate || null },
  }));
}

export async function cancelDelegation(id: number): Promise<Result<unknown>> {
  if (!(await isHead())) return DENIED;
  return run(() => bFetch(`/api/approvals/delegations/${id}/cancel`, { method: "POST" }));
}

export async function requestAgain(draftId: number): Promise<Result<{ requested: number; results: { message: string }[] }>> {
  if (!(await isStaff())) return DENIED;
  return run(() =>
    bFetch<{ requested: number; results: { message: string }[] }>("/api/approvals/requests", {
      method: "POST",
      body: { draft_ids: [draftId] },
    }),
  );
}
