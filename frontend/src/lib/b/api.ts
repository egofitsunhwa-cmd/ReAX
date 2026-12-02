// B 파트(관심사·콘텐츠·메일 초안) API 호출. 서버에서만 호출합니다. 브라우저는 백엔드에 직접 접속하지 않습니다.
// 모든 호출에 로그인 토큰(Authorization: Bearer)을 붙입니다. 서버 함수가 직접 POST로도 호출될 수 있으므로
// 호출하는 쪽(서버 액션)에서 getRole() 로 권한을 읽고, 최종 검증은 백엔드가 합니다.
import { connection } from "next/server";

import { getToken } from "./role-server";

const API_URL = process.env.REAX_API_URL ?? "http://127.0.0.1:8000";
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

type Params = Record<string, string | number | boolean | undefined | null>;

function query(params?: Params): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

function detailText(body: unknown): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d))
    return d
      .map((x) => (x as { msg?: string }).msg ?? "")
      .filter(Boolean)
      .join(", ");
  return "요청을 처리하지 못했습니다";
}

export async function bFetch<T>(
  path: string,
  opts: { method?: string; params?: Params; body?: unknown } = {},
): Promise<T> {
  await connection(); // 빌드 시점이 아니라 요청할 때마다 조회합니다.
  const token = await getToken();
  if (!token) throw new ApiError(401, "로그인이 필요합니다.");
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}${query(opts.params)}`, {
      method: opts.method ?? "GET",
      cache: "no-store",
      headers: {
        Authorization: `Bearer ${token}`,
        ...(opts.body !== undefined
          ? { "Content-Type": "application/json" }
          : {}),
      },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new ApiError(0, "백엔드 API 서버에 연결할 수 없습니다.");
  }
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) throw new ApiError(response.status, detailText(data));
  return data as T;
}

/** 화면에 보여 줄 오류 문장. 서버 액션 결과로 클라이언트에 그대로 전달합니다. */
export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 401) return "로그인이 만료되었습니다. 다시 로그인해 주세요.";
    if (e.status === 403)
      return "이 권한으로는 볼 수 없는 정보입니다. 본부장 또는 운영 매니저 권한으로 전환해 주세요.";
    return e.message;
  }
  return "요청을 처리하지 못했습니다.";
}
