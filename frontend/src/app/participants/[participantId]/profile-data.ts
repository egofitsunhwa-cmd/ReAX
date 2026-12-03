// 서버 전용: 참가자 상세의 "관심사 추출"과 "참가자 요약"에 쓸 B 파트 데이터를 읽습니다.
// 권한이 없거나(403) 아직 분석 전(404)이어도 상세 화면의 나머지는 그대로 보이도록 항목별로 결과를 돌려줍니다.
import { ApiError, bFetch, errorText } from "@/lib/b/api";
import type { ContactHistory, InterestProfile, InterestRecord } from "@/lib/b/types";

export type Part<T> = { ok: true; data: T } | { ok: false; message: string; missing: boolean };

async function part<T>(fn: () => Promise<T>, missingText: string): Promise<Part<T>> {
  try {
    return { ok: true, data: await fn() };
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return { ok: false, message: missingText, missing: true };
    if (!(e instanceof ApiError)) console.error("참가자 상세 데이터 오류", e);
    return { ok: false, message: errorText(e), missing: false };
  }
}

export type ProfileBundle = {
  profile: Part<InterestProfile>;
  history: Part<ContactHistory>;
  /** 이 참가자의 행사별 관심사 분석 결과(수정 대상) */
  records: InterestRecord[];
  /** 관심사 수정 선택지 */
  topics: string[];
};

export async function loadProfileBundle(participantId: string, canAnalyze = true): Promise<ProfileBundle> {
  // 새 참가자이거나 새 행사·설문이 들어와 낡은 경우에만 서버가 그 사람을 분석합니다 (이미 최신이면 아무것도 하지 않음).
  if (canAnalyze) await bFetch(`/api/interest-profiles/${participantId}/ensure`, { method: "POST" }).catch(() => null);
  const [profile, history, all] = await Promise.all([
    part(() => bFetch<InterestProfile>(`/api/interest-profiles/${participantId}`), "분석할 수 있는 정보가 아직 없습니다."),
    part(() => bFetch<ContactHistory>(`/api/participants/${participantId}/contact-history`), "연락 이력을 찾을 수 없습니다."),
    bFetch<InterestRecord[]>("/api/interests").catch(() => [] as InterestRecord[]),
  ]);
  const records = all.filter((r) => r.participant_id === participantId).sort((a, b) => b.event_id.localeCompare(a.event_id));
  const topics = [...new Set(all.map((r) => r.primary_topic).filter((t) => t !== "분류 불가"))].sort();
  return { profile, history, records, topics };
}
