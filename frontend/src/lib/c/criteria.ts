// 연락 기준(O-11) 데이터 모양과 순수 함수. 백엔드 /api/contact-criteria 응답 그대로입니다. C 파트(한지원)

export type CriterionValue = boolean | number | string | string[];

export type Criterion = {
  key: string;
  label: string;
  type: "bool" | "int" | "time" | "list" | "dates" | "weekday";
  value: CriterionValue;
  /** 처음 값 */
  default: CriterionValue;
  /** 처음 값에서 바뀐 항목 */
  changed: boolean;
  fr: string;
  owner: string;
  /** false 면 정책으로 고정된 값 (보기만) */
  editable: boolean;
  note: string;
  min: number | null;
  max: number | null;
  /** 김선화 요구사항 등 출처 표시 (내 항목은 null) */
  source: string | null;
  updated_by: string | null;
  updated_at: string | null;
  /** 실제 규칙에 연결되어 적용 중인가 */
  applied: boolean;
  pending_requests: number;
};

export type CriteriaPage = {
  groups: { group: string; items: Criterion[] }[];
  applies_from: string;
  can_edit: boolean;
  can_request: boolean;
  /** 본부장에게만 */
  pending_requests: number | null;
};

export type MailRule = {
  kind: string;
  label: string;
  who: string;
  attended: string;
  consent: string;
  note: string;
  reasons: string[];
  /** 제외가 아니라 보류로 다루는 사유 (예: '보류 · 영업팀에 넘어감') */
  holds?: string[];
};

export type CriteriaHistory = {
  id: number;
  key: string;
  label: string;
  action: "change" | "reset" | "request_applied" | "request_rejected";
  old_value: CriterionValue | null;
  new_value: CriterionValue | null;
  reason: string;
  actor: string;
  /** 화면에 보일 이름 (없으면 아이디) */
  actor_name?: string;
  actor_role: string;
  requested_by: string | null;
  requested_by_name?: string | null;
  changed_at: string;
};

export type ChangeRequest = {
  id: number;
  key: string;
  label: string;
  /** 지금 값 (본부장이 '지금 값 → 새 값'으로 판단) */
  current_value: CriterionValue | null;
  proposed_value: CriterionValue;
  reason: string;
  requested_by: string;
  /** 화면에 보일 요청자 이름 */
  requested_by_name: string;
  status: "pending" | "applied" | "rejected";
  decided_by: string | null;
  decided_by_name: string | null;
  /** 반려 이유 (적용할 때는 메모) */
  decision_note: string | null;
  created_at: string;
  decided_at: string | null;
};

export type ChangeRequests = { pending_count: number; requests: ChangeRequest[] };

export const ACTION_LABEL: Record<CriteriaHistory["action"], string> = {
  change: "변경",
  reset: "처음 값으로",
  request_applied: "변경 요청 적용",
  request_rejected: "변경 요청 반려",
};

export const REQUEST_STATUS: Record<ChangeRequest["status"], string> = { pending: "대기", applied: "적용", rejected: "반려" };

/** 화면 시각 표시: 2026-12-03T09:05:00+00:00 → 12월 3일 18:05 (한국 시각) */
export function formatWhen(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const k = new Date(d.getTime() + 9 * 3600_000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${k.getUTCMonth() + 1}월 ${k.getUTCDate()}일 ${p(k.getUTCHours())}:${p(k.getUTCMinutes())}`;
}

export const flatItems = (page: CriteriaPage): Criterion[] => page.groups.flatMap((g) => g.items);

export const sameValue = (a: CriterionValue, b: CriterionValue): boolean => JSON.stringify(a) === JSON.stringify(b);

/** 화면에서 고친 값 중 지금 값과 다른 것만 */
export function pendingChanges(items: Criterion[], draft: Record<string, CriterionValue>): { item: Criterion; value: CriterionValue }[] {
  return items
    .filter((i) => i.editable && i.applied && i.key in draft && !sameValue(draft[i.key], i.value))
    .map((item) => ({ item, value: draft[item.key] }));
}

/** 사람이 읽는 값. 켜짐/꺼짐, 목록은 쉼표로 */
export function formatValue(type: Criterion["type"], v: CriterionValue | null, key = ""): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "boolean") return v ? "켜짐" : "꺼짐";
  if (Array.isArray(v)) return v.length ? v.join(", ") : "없음";
  if (type === "int") {
    if (key === "handoff_due_days") return `영업일 ${v}일`;
    if (key.endsWith("_days")) return `${v}일`;
  }
  return String(v);
}

/** FR-106 발송 제외 사유 9개와 뜻. 이름은 백엔드 consent/reasons.py 와 같다 (메일 종류별 쓰임은 /rules 응답). */
export const EXCLUSION_REASONS: { reason: string; meaning: string }[] = [
  { reason: "불참", meaning: "행사에 오지 않은 사람 (동의한 불참자는 정기 콘텐츠·뉴스레터는 받음)" },
  { reason: "수신 미동의", meaning: "마케팅 수신에 동의하지 않음 (질문이 있으면 답변 메일, 없으면 감사 메일만)" },
  { reason: "동의 미확인", meaning: "동의 여부를 알 수 없어 미동의로 보고 확인이 필요함" },
  { reason: "연락처 확인 필요", meaning: "이메일이 없거나 형식이 틀려 어떤 메일도 보내지 않음" },
  { reason: "영업팀에 넘어감", meaning: "영업팀이 맡은 고객의 맞춤·답변 메일은 제외가 아니라 보류 — 초안은 만들어지고 본부장이 승인 현황에서 한 통씩 풀어 보낼 수 있음" },
  { reason: "이미 보냄", meaning: "같은 메일을 이미 보냄" },
  { reason: "관련 글 없음", meaning: "이번 회차에 보낼 관심사 맞는 글이 없음" },
  { reason: "기한 지남", meaning: "행사 후 7일이 지나 새로 만들거나 보내지 않음" },
  { reason: "현장에서 이미 답함", meaning: "행사장에서 이미 답한 질문이라 답변 메일을 보내지 않음" },
];
