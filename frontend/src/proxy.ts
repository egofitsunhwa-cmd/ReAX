// 로그인하지 않았거나 세션이 만료된 요청은 로그인 화면으로 보냅니다 (optimistic check).
// 토큰 서명·계정 상태의 최종 검증은 백엔드가 모든 API 요청마다 합니다.
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { parseSession, SESSION_COOKIE } from "@/lib/b/session-core";
import { canVisit, ROLE_HOME } from "@/lib/c/role-access";

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const raw = request.cookies.get(SESSION_COOKIE)?.value;
  const session = parseSession(raw);

  if (pathname === "/login") {
    return session ? NextResponse.redirect(new URL(ROLE_HOME[session.role], request.url)) : NextResponse.next();
  }
  if (!session) {
    const url = new URL("/login", request.url);
    if (pathname !== "/") url.searchParams.set("next", pathname + search);
    if (raw) url.searchParams.set("expired", "1");
    return NextResponse.redirect(url);
  }
  // C(한지원) FR-168: 역할이 들어갈 수 없는 화면은 주소를 직접 입력해도 첫 화면으로 보냅니다 (권한정책 v0.9)
  if (!canVisit(session.role, pathname)) {
    const home = new URL(ROLE_HOME[session.role], request.url);
    home.searchParams.set("denied", pathname);
    return NextResponse.redirect(home);
  }
  return NextResponse.next();
}

export const config = {
  // 정적 파일·이미지·파비콘은 제외
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:png|jpg|svg|ico|webp)$).*)"],
};
