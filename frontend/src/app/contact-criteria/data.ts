import { ApiError, bFetch, errorText } from "@/lib/b/api";
import type { ChangeRequests, CriteriaPage, MailRule } from "@/lib/c/criteria";

export type CriteriaData = {
  page: CriteriaPage;
  rules: MailRule[];
  /** 본부장에게만 (대기 중인 매니저 변경 요청) */
  requests: ChangeRequests | null;
  /** 매니저에게만 (내가 보낸 변경 요청과 결과) */
  mine?: ChangeRequests | null;
};

export type CriteriaResult = { ok: true; data: CriteriaData } | { ok: false; message: string };

/** 연락 기준 화면 데이터. 영업팀은 백엔드가 403 으로 막는다 (권한정책 v0.9). */
export async function loadCriteria(role: "head" | "ops" | "sales"): Promise<CriteriaResult> {
  try {
    const [page, rules, requests, mine] = await Promise.all([
      bFetch<CriteriaPage>("/api/contact-criteria"),
      bFetch<{ rules: MailRule[] }>("/api/contact-criteria/rules"),
      role === "head"
        ? bFetch<ChangeRequests>("/api/contact-criteria/change-requests", { params: { status: "pending" } })
        : Promise.resolve(null),
      role === "ops"
        ? bFetch<ChangeRequests>("/api/contact-criteria/change-requests", { params: { mine: "true" } })
        : Promise.resolve(null),
    ]);
    return { ok: true, data: { page, rules: rules.rules, requests, mine } };
  } catch (e) {
    if (!(e instanceof ApiError)) console.error("연락 기준 조회 오류", e);
    return { ok: false, message: errorText(e) };
  }
}
