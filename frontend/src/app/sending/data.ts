// 서버 전용: 발송 일정 화면이 처음 열릴 때 읽는 데이터.
import { bFetch, errorText } from "@/lib/b/api";
import type { Role } from "@/lib/b/role";
import { getRole } from "@/lib/b/role-server";

import type { Alerts, Calendar } from "./types";

export type SendingData = { calendar: Calendar; alerts: Alerts; role: Role };

export async function loadSending(start?: string): Promise<{ ok: true; data: SendingData } | { ok: false; message: string }> {
  try {
    const [calendar, alerts, role] = await Promise.all([
      bFetch<Calendar>("/api/sending/schedule", { params: { start, days: 7 } }),
      bFetch<Alerts>("/api/sending/alerts"),
      getRole(),
    ]);
    return { ok: true, data: { calendar, alerts, role } };
  } catch (e) {
    return { ok: false, message: errorText(e) };
  }
}
