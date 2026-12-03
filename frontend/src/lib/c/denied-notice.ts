// C(한지원) FR-168 못 들어가는 화면 안내 — proxy 가 ?denied=주소 를 붙여 첫 화면으로 보낼 때 띄울 문구.
// 권한 표(role-access.ts)는 읽기만 한다.
import { ROLE_LABEL } from "@/lib/b/role";
import { SCREEN_ROLES } from "@/lib/c/role-access";

/** 막힌 화면 이름과 볼 수 있는 역할을 알려 주는 문구. 값이 이상하면 null */
export function deniedNotice(denied: string | null | undefined): string | null {
  if (!denied || !denied.startsWith("/") || denied.length > 200) return null;
  const path = denied.split("?")[0];
  const rule = SCREEN_ROLES.find((s) => s.path && (path === s.path || path.startsWith(`${s.path}/`)));
  if (!rule) return "그 화면은 지금 역할로 볼 수 없어서 첫 화면으로 이동했습니다.";
  const who = rule.roles.map((r) => ROLE_LABEL[r]).join("·");
  return `'${rule.label}' 화면은 ${who}만 볼 수 있어서 첫 화면으로 이동했습니다.`;
}
