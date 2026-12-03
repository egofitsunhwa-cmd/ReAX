// 서버 전용: 화면의 '오늘'. 시연에서는 백엔드 기준일(REAX_AS_OF)을 따라 모든 화면이 같은 날짜를 씁니다.
import { bFetch } from "@/lib/b/api";

/** `YYYY-MM-DD`. 백엔드에 닿지 못하면 서울 기준 오늘 날짜. */
export async function getAsOf(): Promise<string> {
  try {
    return (await bFetch<{ as_of: string }>("/api/sales/today")).as_of;
  } catch {
    return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(new Date());
  }
}
