// C(한지원) FR-167 사용자 목록 · 역할 바꾸기 — 화면과 서버 액션이 같이 쓰는 타입과 순수 함수.
import type { Role } from "@/lib/b/role";

export type UserRow = {
  login_id: string;
  name: string;
  role: Role;
  role_label: string;
  active: boolean;
  last_login_at: string | null;
};

export type RoleChange = {
  id: number;
  login_id: string;
  name: string;
  old_role: Role;
  new_role: Role;
  reason: string | null;
  changed_by: string;
  changed_by_name: string;
  changed_at: string;
};

/** 피그마 H-12 역할 배지 색: 본부장 초록, 매니저 파랑, 영업팀장 주황 */
export const ROLE_TONE = { head: "brand", ops: "info", sales: "warn" } as const;

/** "12.01 09:12" (한국 시간). 접속 기록이 없으면 "-" */
export function shortTime(iso: string | null): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "-";
  const p = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(d);
  const v = (t: string) => p.find((x) => x.type === t)?.value ?? "";
  return `${v("month")}.${v("day")} ${v("hour")}:${v("minute")}`;
}

/** 이 사람의 역할 바꾸기 버튼을 보여 줄지 (최종 판단은 백엔드) */
export function canChangeRole(me: string, u: UserRow): boolean {
  return u.active && u.login_id !== me;
}
