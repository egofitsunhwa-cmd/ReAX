// 답변 메일의 '답' 담당 지정(FR-199) 데이터 모양과 순수 함수. 백엔드 /api/consent/answer-needed 응답 그대로입니다. C 파트(한지원)

export type AssigneeRole = "ops" | "sales";

export type NeededAnswer = {
  draft_id: number;
  event_id: string | null;
  event_name: string | null;
  question: string | null;
  status: string;
  /** 본부장이 지정했는가. 아니면 운영 매니저가 먼저 쓴다 */
  assigned: boolean;
  assignee_role: AssigneeRole;
  assignee_name: string | null;
  note: string | null;
  assigned_by: string | null;
  assigned_at: string | null;
  state: "open" | "done";
  /** 영업팀장에게는 오지 않는다 (누구의 질문인지 가림) */
  participant_id?: string | null;
  name?: string | null;
  company?: string | null;
};

export const ASSIGNEE_LABEL: Record<AssigneeRole, string> = { ops: "운영 매니저", sales: "영업팀장" };

export const assigneeText = (a: Pick<NeededAnswer, "assignee_role" | "assignee_name">): string =>
  a.assignee_name ? `${ASSIGNEE_LABEL[a.assignee_role]} · ${a.assignee_name}` : ASSIGNEE_LABEL[a.assignee_role];

export type AnswerCounts = { total: number; ops: number; sales: number; assigned: number };

export function countAnswers(rows: NeededAnswer[]): AnswerCounts {
  return {
    total: rows.length,
    ops: rows.filter((r) => r.assignee_role === "ops").length,
    sales: rows.filter((r) => r.assignee_role === "sales").length,
    assigned: rows.filter((r) => r.assigned).length,
  };
}

/** 행사 선택·내 담당만 보기 */
export function filterAnswers(rows: NeededAnswer[], eventId: string, mineRole: AssigneeRole | null): NeededAnswer[] {
  return rows.filter((r) => (!eventId || r.event_id === eventId) && (!mineRole || r.assignee_role === mineRole));
}

export function eventsOf(rows: NeededAnswer[]): { id: string; name: string }[] {
  const seen = new Map<string, string>();
  for (const r of rows) if (r.event_id && !seen.has(r.event_id)) seen.set(r.event_id, r.event_name ?? r.event_id);
  return [...seen].map(([id, name]) => ({ id, name }));
}
