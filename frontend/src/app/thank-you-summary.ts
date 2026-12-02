// 서버 전용: 대시보드 "감사 메일 지연·누락" 카드에 쓸 값을 감사 메일 모니터·맞춤 연락 현황 API 에서 계산합니다. (FR-062·063·155·156)
import { ApiError, bFetch } from "@/lib/b/api";
import type { BatchStatus, ThankYouMonitor } from "@/lib/b/types";

export type ThankYouSummary = {
  /** 다음 날 오전 발송 기준을 지킨 행사 수 / 종료된 행사 수 */
  onTime: { ok: number; total: number };
  /** 맞춤 연락이 목표·최대 기한 안에 처리되고 있는 행사 비율(%), 맞춤 연락이 있는 행사가 없으면 null */
  custom: { percent: number; ok: number; total: number } | null;
  /** 문제가 있는 행사(누락·미생성·지연). 위험 순서 */
  risks: { eventId: string; name: string; title: string; detail: string; tone: "danger" | "warn" }[];
  /** 정상으로 예약·완료된 행사 하나(없으면 null) */
  healthy: { eventId: string; name: string; detail: string } | null;
};

export type ThankYouSummaryResult = { ok: true; data: ThankYouSummary } | { ok: false; message: string };

const BAD = new Set(["미생성", "일부 누락", "승인 지연", "발송 지연"]);

export async function loadThankYouSummary(): Promise<ThankYouSummaryResult> {
  try {
    const monitor = await bFetch<ThankYouMonitor[]>("/api/thank-you/monitor");
    const customs = await Promise.all(
      monitor
        .filter((m) => m.ended)
        .map((m) =>
          bFetch<BatchStatus>("/api/drafts/batch/status", { params: { kind: "custom", event_id: m.event_id } })
            .then((s) => ({ m, s }))
            .catch(() => null),
        ),
    );
    return { ok: true, data: summarize(monitor, customs.filter((x): x is { m: ThankYouMonitor; s: BatchStatus } => !!x)) };
  } catch (e) {
    if (e instanceof ApiError && e.status === 403)
      return { ok: false, message: "이 권한으로는 볼 수 없습니다. 본부장·운영 매니저 권한이 필요합니다." };
    return { ok: false, message: "감사 메일 현황을 불러오지 못했습니다." };
  }
}

export function summarize(
  monitor: ThankYouMonitor[],
  customs: { m: ThankYouMonitor; s: BatchStatus }[],
): ThankYouSummary {
  const ended = monitor.filter((m) => m.ended && m.attendees > 0);
  const risky = ended.filter((m) => BAD.has(m.state));
  const withCustom = customs.filter((c) => c.s.drafts > 0);
  const customOk = withCustom.filter((c) => !c.s.expired && !c.s.delay["승인 지연"] && !c.s.delay["발송 지연"]);
  const risks = risky.map((m) => ({
    eventId: m.event_id,
    name: m.name,
    title: `${m.name} 감사 메일 ${m.state === "미생성" ? "미생성" : m.state === "일부 누락" ? "일부 누락" : m.state}`,
    detail:
      m.state === "미생성" || m.state === "일부 누락"
        ? `행사 종료 · 초안 없음 ${m.missing || m.attendees}명`
        : `예정 ${m.scheduled_send_at.slice(5, 16).replace("T", " ").replace("-", ".")} · 지연 ${m.overdue_days ?? 0}일 · ${m.overdue}건`,
    tone: (m.state === "미생성" || m.state === "일부 누락" ? "danger" : "warn") as "danger" | "warn",
  }));
  risks.sort((a, b) => (a.tone === b.tone ? 0 : a.tone === "danger" ? -1 : 1));
  const good = ended.find((m) => !BAD.has(m.state));
  return {
    onTime: { ok: ended.length - risky.length, total: ended.length },
    custom: withCustom.length
      ? { percent: Math.round((customOk.length / withCustom.length) * 100), ok: customOk.length, total: withCustom.length }
      : null,
    risks,
    healthy: good
      ? { eventId: good.event_id, name: good.name, detail: `${good.state} · 보냄(가상) ${good.sent}/${good.drafts}` }
      : null,
  };
}
