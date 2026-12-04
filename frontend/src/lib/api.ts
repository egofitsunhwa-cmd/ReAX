// 서버 컴포넌트에서만 호출합니다. 브라우저는 백엔드에 직접 접속하지 않습니다.
import { connection } from "next/server";

import { getToken } from "./b/role-server";

const API_URL = process.env.REAX_API_URL ?? "http://127.0.0.1:8000";

/** 로그인 토큰을 붙입니다. 토큰을 따로 주면(동일인 병합 토큰 등) 그것을 씁니다. */
async function authHeaders(token?: string): Promise<Record<string, string>> {
  const value = token ?? (await getToken());
  return value ? { Authorization: `Bearer ${value}` } : {};
}

export type EventDetail = {
  event_id: string;
  name: string;
  event_type: string;
  event_format: "오프라인" | "온라인" | null;
  event_date: string;
  ended_at: string | null;
  materials_url: string | null;
  survey_url: string | null;
  reported_application_count: number | null;
  reported_attendance_count: number | null;
  applications: number;
  attended: number;
  absent: number;
  unknown: number;
};

export async function get<T>(path: string, token?: string): Promise<T> {
  await connection(); // 빌드 시점이 아니라 요청할 때마다 조회합니다.
  const response = await fetch(`${API_URL}${path}`, {
    cache: "no-store",
    headers: await authHeaders(token),
  });
  if (!response.ok) {
    throw new Error(`API ${path} responded ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function postFile<T>(
  path: string,
  file: File,
  token?: string,
): Promise<{ ok: true; data: T } | { ok: false; message: string }> {
  const body = new FormData();
  body.set("file", file, file.name);
  const headers = await authHeaders(token);
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { method: "POST", body, headers });
  } catch {
    return { ok: false, message: "백엔드 API 서버에 연결할 수 없습니다." };
  }
  if (response.ok) return { ok: true, data: (await response.json()) as T };

  // 파일 검증 오류의 detail은 { message }, 그 밖에는 문자열일 수 있습니다.
  const error = await response.json().catch(() => null);
  const detail = error?.detail;
  const message =
    typeof detail === "string" ? detail : (detail?.message as unknown);
  return {
    ok: false,
    message:
      typeof message === "string"
        ? message
        : `요청에 실패했습니다. (${response.status})`,
  };
}

/** 404는 null로 돌려줍니다. */
export async function getOrNull<T>(path: string): Promise<T | null> {
  await connection();
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store", headers: await authHeaders() });
  if (response.status === 404) return null;
  if (!response.ok) {
    throw new Error(`API ${path} responded ${response.status}`);
  }
  return (await response.json()) as T;
}

/** 상태 코드에 따라 화면에서 다르게 처리하는 JSON 요청입니다. */
export async function postJson(path: string, body: unknown, token: string) {
  const response = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => null);
  return { status: response.status, data };
}

export function getEvents() {
  return get<EventDetail[]>("/api/events");
}
