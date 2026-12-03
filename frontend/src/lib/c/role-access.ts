// C(한지원) FR-168 역할별 화면 — 역할마다 첫 화면과 들어갈 수 있는 화면 (권한정책 v0.9 2장·4.1·5.4·5.5).
// proxy(주소 직접 입력 차단)와 사이드바(메뉴 감춤)가 같이 쓰는 순수 함수입니다. 최종 권한 검증은 백엔드가 합니다 (NFR-007).
import type { Role } from "@/lib/b/role";

/** 로그인 뒤 첫 화면 (사용자 결정 12-02). 본부장은 승인 큐(/approvals, feature/approval-workflow 화면),
 *  매니저는 대시보드, 영업팀은 영업 인계(영업팀 대시보드, 권한정책 5.4). 메뉴의 대시보드는 그대로 누구나 열 수 있다. */
export const ROLE_HOME: Record<Role, string> = { head: "/approvals", ops: "/", sales: "/sales" };

/** 화면(메뉴 이름) → 들어갈 수 있는 역할. 표에 없는 화면은 세 역할 모두 들어갈 수 있다. */
export const SCREEN_ROLES: { label: string; path?: string; roles: Role[] }[] = [
  { label: "행사 관리", path: "/events", roles: ["head", "ops"] },
  { label: "데이터 등록", path: "/import", roles: ["head", "ops"] }, // FR-173 명단·설문 등록
  { label: "현장 메모", path: "/field-notes", roles: ["head", "ops"] }, // 영업팀은 현장 메모를 쓰지 않음 (v0.9 5.5)
  { label: "관심사·콘텐츠", path: "/interests", roles: ["head", "ops"] },
  { label: "메일 초안", path: "/drafts", roles: ["head", "ops"] }, // 승인 전 초안 본문은 영업팀에 안 보임 (5.4)
  // 답변 담당(/answer-assignments)은 일부러 표에 넣지 않는다: 영업팀장도 지정받은 질문의 답을 쓴다 (FR-199, 사용자 결정 12-03)
  { label: "승인 현황", path: "/approvals", roles: ["head", "ops"] },
  { label: "발송 일정", path: "/sending", roles: ["head", "ops"] },
  { label: "연락 기준", path: "/contact-criteria", roles: ["head", "ops"] },
  { label: "사용자·권한", path: "/users", roles: ["head", "ops"] }, // 4.1 사용자·권한은 매니저·본부장
];

/** 메뉴를 이 역할에게 보여 줄지 */
export function canSeeMenu(role: Role, label: string): boolean {
  const rule = SCREEN_ROLES.find((s) => s.label === label);
  return !rule || rule.roles.includes(role);
}

/** 이 역할이 이 주소에 들어갈 수 있는지 (하위 경로 포함) */
export function canVisit(role: Role, pathname: string): boolean {
  const rule = SCREEN_ROLES.find((s) => s.path && (pathname === s.path || pathname.startsWith(`${s.path}/`)));
  return !rule || rule.roles.includes(role);
}

/** 로그인 뒤 갈 곳: 돌아갈 주소가 따로 없으면 역할의 첫 화면, 있어도 못 들어가는 화면이면 첫 화면 */
export function landingFor(role: Role, next: string): string {
  if (next === "/" || !next) return ROLE_HOME[role];
  return canVisit(role, next.split("?")[0]) ? next : ROLE_HOME[role];
}
