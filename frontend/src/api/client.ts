import type { Role } from './types';

// 로그인(feature/security)이 붙기 전까지 쓰는 임시 권한 헤더. 로그인이 붙으면 이 파일의 headers() 만 바꾼다.
const ACTOR: Record<Role, string> = { head: 'web.head', ops: 'web.ops', sales: 'web.sales' };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

type Params = Record<string, string | number | boolean | undefined | null>;

function toQuery(params?: Params): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== undefined && v !== null && v !== '') q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : '';
}

function detailText(body: unknown): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map((x) => (x as { msg?: string }).msg ?? '').filter(Boolean).join(', ');
  return '요청을 처리하지 못했습니다';
}

export async function request<T>(
  role: Role,
  path: string,
  opts: { method?: string; params?: Params; body?: unknown } = {},
): Promise<T> {
  const res = await fetch(path + toQuery(opts.params), {
    method: opts.method ?? 'GET',
    headers: {
      'X-Role': role,
      'X-User': ACTOR[role],
      ...(opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, detailText(data));
  return data as T;
}
