"use server";

import { postFile } from "@/lib/api";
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
  }>(form, "confirm");
  if (!result.ok) return result;
  const { inserted, updated } = result.data;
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

  let path: string;
  if (kind === "survey") {
    path =
      mode === "validate"
        ? "/api/surveys/validate"
        : "/api/surveys/import?skip_invalid=true";
  } else if (kind === "roster" && typeof eventId === "string" && eventId) {
    const roster = `/api/events/${encodeURIComponent(eventId)}/roster`;
    path =
      mode === "validate"
        ? `${roster}/validate`
        : `${roster}?skip_invalid=true`;
  } else {
    return { ok: false, message: "행사를 선택해 주세요." };
  }

  return postFile<T>(path, file);
}
