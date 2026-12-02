// 서버 전용: 대시보드 "관심사 분포 · 콘텐츠 인사이트" 카드에 쓸 값을 B 파트 API 에서 계산합니다.
import { ApiError, bFetch } from "@/lib/b/api";
import type { InterestRecord, Unmet } from "@/lib/b/types";

const UNCLASSIFIED = "분류 불가";
const TOP = 3;

export type InterestInsight = {
  /** 분류된 참가자 기록 중 비중이 큰 주제 순 (상위 3개) */
  topics: { topic: string; count: number; percent: number }[];
  /** 분포 계산에 쓴 분류된 기록 수 */
  total: number;
  /** 콘텐츠 기획 제안: 관심은 큰데 답하는 발행 글이 부족한 주제 */
  gap: { topic: string; reason: "no_article" | "unmet_questions" } | null;
};

export type InterestInsightResult =
  | { ok: true; data: InterestInsight }
  | { ok: false; message: string };

/** 권한이 없거나(403) B 파트 API 가 없어도 대시보드 전체가 깨지지 않게 결과로 돌려줍니다. */
export async function loadInterestInsight(): Promise<InterestInsightResult> {
  try {
    const [records, unmet] = await Promise.all([
      bFetch<InterestRecord[]>("/api/interests"),
      bFetch<Unmet>("/api/interests/unmet"),
    ]);
    return { ok: true, data: summarize(records, unmet) };
  } catch (e) {
    if (e instanceof ApiError && e.status === 403)
      return {
        ok: false,
        message: "이 권한으로는 볼 수 없습니다. 본부장·운영 매니저 권한이 필요합니다.",
      };
    return { ok: false, message: "관심사 분석 결과를 불러오지 못했습니다." };
  }
}

export function summarize(records: InterestRecord[], unmet: Unmet): InterestInsight {
  const counts = new Map<string, number>();
  for (const r of records) {
    if (r.primary_topic === UNCLASSIFIED) continue;
    counts.set(r.primary_topic, (counts.get(r.primary_topic) ?? 0) + 1);
  }
  const total = [...counts.values()].reduce((a, b) => a + b, 0);
  const sorted = [...counts.entries()].sort(
    (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
  );
  const topics = sorted.slice(0, TOP).map(([topic, count]) => ({
    topic,
    count,
    percent: total ? Math.round((count / total) * 100) : 0,
  }));

  // 발행 글이 아예 없는 주제 → 추천할 글이 없는 주제 → 답 못 한 질문이 많은 주제 순으로 제안합니다.
  const noArticle = new Set([
    ...unmet["발행 글이 없는 주제"],
    ...unmet["추천 글 없는 관심사"].map(([t]) => t),
  ]);
  const pickNoArticle = sorted.find(([t]) => noArticle.has(t));
  const pickUnmet = unmet["주제별 미충족 질문 수"][0];
  const gap = pickNoArticle
    ? { topic: pickNoArticle[0], reason: "no_article" as const }
    : pickUnmet
      ? { topic: pickUnmet[0], reason: "unmet_questions" as const }
      : null;
  return { topics, total, gap };
}
