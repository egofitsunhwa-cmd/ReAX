"use server";

import { postFile } from "@/lib/api";
import { getToken } from "@/lib/b/role-server";
import type {
  ConfirmResult,
  Failure,
  ImportPreview,
  ValidateResult,
} from "@/lib/imports";

export async function validateImport(form: FormData): Promise<ValidateResult> {
  const result = await send<ImportPreview>(form, "validate");
  return result.ok ? { ok: true, preview: result.data } : result;
}

export async function confirmImport(form: FormData): Promise<ConfirmResult> {
  const result = await send<{
    inserted: number;
    updated?: number;
    linked?: number;
    review_required?: number;
    duplicates?: number;
  }>(form, "confirm");
  if (!result.ok) return result;
  const { inserted, updated, linked, review_required, duplicates } = result.data;
  if (linked !== undefined) {
    return { ok: true, summary: `등록했습니다. 신규 ${inserted}건 · 참가자 연결 ${linked}건 · 연결 확인 필요 ${review_required ?? 0}건 · 중복 ${duplicates ?? 0}건` };
  }
  const changes = updated === undefined ? "" : ` · 갱신 ${updated}건`;
  return { ok: true, summary: `등록했습니다. 신규 ${inserted}건${changes}` };
}

async function send<T>(
  form: FormData,
  mode: "validate" | "confirm",
): Promise<{ ok: true; data: T } | Failure> {
  const kind = form.get("kind");
  const eventId = form.get("eventId");
  const file = form.get("file");
  if (!(file instanceof File)) {
    return { ok: false, message: "파일을 선택해 주세요." };
  }

  if (kind === "contacts") {
    const token = await getToken();
    if (!token) return { ok: false, message: "다시 로그인해 주세요." };
    return postFile<T>(`/api/contacts/${mode === "validate" ? "validate" : "import"}`, file, token);
  }

  let path: string;
  if (kind === "survey") {
    path =
      mode === "validate"
        ? "/api/surveys/validate?include_standardized=true"
        : "/api/surveys/import?skip_invalid=true";
  } else if (kind === "roster" && typeof eventId === "string" && eventId) {
    const roster = `/api/events/${encodeURIComponent(eventId)}/roster`;
    path =
      mode === "validate"
        ? `${roster}/validate?include_standardized=true`
        : `${roster}?skip_invalid=true`;
  } else {
    return { ok: false, message: "행사를 선택해 주세요." };
  }

  return postFile<T>(path, file);
}
