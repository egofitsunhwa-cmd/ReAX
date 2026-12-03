// Figma 노드 12:2 "H-01 대시보드"
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ds";
import { getRole } from "@/lib/b/role-server";

import { type Dashboard, loadDashboard } from "./dashboard-data";
import { type InterestInsightResult, loadInterestInsight } from "./interest-insight";
import { SalesLeadFunnel } from "./sales-lead-funnel"; // 영업 리드 퍼널 연결 — 김선화 확인 필요
import { type ThankYouSummaryResult, completionKpi, loadThankYouSummary, rowState } from "./thank-you-summary";

export const metadata: Metadata = { title: "대시보드" };

const EMPTY = "—";

export default function DashboardPage() {
  return (
    <Suspense fallback={<Screen eventCount={null} />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  // C(한지원) FR-168: 영업팀장은 승인·감사 메일·관심사 카드를 쓸 수 없어(권한정책 v0.9 5.4) 그 카드들을 뺀다. 영업 숫자는 Kpis 의 영업 리드 퍼널(feat/sales-lead-funnel)이 보여 준다.
  if ((await getRole()) === "sales") {
    const [data, thankYou] = await Promise.all([loadDashboard(), loadThankYouSummary()]);
    return (
      <Screen eventCount={data.events.length} today={data.today}>
        <Kpis data={data} thankYou={thankYou} />
        <div className="flex items-start gap-4">
          <EventChart data={data} />
          <div className="flex w-[520px] shrink-0 flex-col gap-4">
            <Consent data={data} />
          </div>
        </div>
      </Screen>
    );
  }
  // 관심사 분석은 별도 API 라 실패해도 나머지 대시보드는 그대로 보입니다.
  const [data, insight, thankYou] = await Promise.all([
    loadDashboard(),
    loadInterestInsight(),
    loadThankYouSummary(),
  ]);
  return (
    <Screen eventCount={data.events.length} today={data.today}>
      <Kpis data={data} thankYou={thankYou} />
      <div className="flex items-start gap-4">
        <Approvals />
        <ThankYouMails summary={thankYou} />
      </div>
      <div className="flex items-start gap-4">
        <EventChart data={data} />
        {/* 윗줄(승인 대기 현황 · 감사 메일)과 같은 1:1 비율로 두어 왼쪽 카드 폭과 세로 정렬을 맞춥니다. */}
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <Interests insight={insight} />
          <Consent data={data} />
        </div>
      </div>
    </Screen>
  );
}

function Screen({
  eventCount,
  today,
  children,
}: {
  eventCount: number | null;
  today?: string;
  children?: React.ReactNode;
}) {
  return (
    <AppShell
      current="대시보드"
      breadcrumb="운영 / 대시보드"
      eventCount={eventCount}
    >
      <div className="flex min-w-0 flex-col gap-1">
        <h1 className="text-2xl font-bold text-ds-strong">대시보드</h1>
        <p className="text-xs text-ds-muted">
          행사 후속 관리 현황 · 기준일 {today ?? EMPTY} (시연 기준일 변경 가능)
        </p>
      </div>
      {children}
    </AppShell>
  );
}

const card = "flex min-w-0 flex-1 flex-col rounded-xl border border-ds-line bg-ds-surface p-5";

function Card({
  title,
  badge,
  gap = "gap-3.5",
  className = "",
  children,
}: {
  title: string;
  badge?: React.ReactNode;
  gap?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={`${card} ${gap} ${className}`}>
      <div className="flex items-center gap-2">
        <h2 className="min-w-0 flex-1 text-base font-bold text-ds-strong">
          {title}
        </h2>
        {badge}
      </div>
      {children}
    </section>
  );
}

function Kpis({ data, thankYou }: { data: Dashboard; thankYou: ThankYouSummaryResult }) {
  // 후속 연락 완료율 = 감사 메일 발송률. 영업 리드는 퍼널 칸(sales-lead-funnel)이 따로 그립니다 — 김선화 확인 필요
  const completion = completionKpi(thankYou);
  const items = [
    { label: "진행 중 행사", value: `${data.events.length}건`, sub: "" },
    { label: "누적 참석자", value: `${data.attended.toLocaleString("ko-KR")}명`, sub: "" },
    { label: "후속 연락 완료율", value: completion.value, sub: completion.sub },
  ];
  return (
    <div className="flex items-stretch gap-4">
      {items.map(({ label, value, sub }) => (
        <dl
          key={label}
          className="flex min-w-0 flex-1 flex-col gap-1.5 rounded-xl border border-ds-line bg-ds-surface px-5 py-4"
        >
          <dt className="text-xs text-ds-muted">{label}</dt>
          <dd className="text-2xl font-bold whitespace-nowrap text-ds-strong">{value}</dd>
          {sub && <dd className="text-xs text-ds-muted">{sub}</dd>}
        </dl>
      ))}
      <SalesLeadFunnel />
    </div>
  );
}

/** 승인 기능이 없어 목록은 비어 있습니다. */
function Approvals() {
  return (
    <Card title="승인 대기 현황" badge={<Badge>{EMPTY}</Badge>}>
      <p className="border-b border-ds-line py-2.5 text-sm text-ds-muted">
        {EMPTY}
      </p>
      <span className="self-start px-4 py-2 text-sm font-medium text-ds-brand-600">
        승인 현황으로 이동 →
      </span>
    </Card>
  );
}

function HBar({
  label,
  value,
}: {
  label: string;
  value?: { percent: number; text: string; color: string };
}) {
  return (
    <div className="flex items-center gap-2.5">
      <p title={label} className="w-36 shrink-0 truncate text-xs text-ds-text">{label}</p>
      <div className="h-2 w-[220px] min-w-0 overflow-hidden rounded bg-ds-neutral">
        {value && (
          <div
            className={`h-2 rounded ${value.color}`}
            style={{ width: `${value.percent}%` }}
          />
        )}
      </div>
      <p className="text-xs font-medium whitespace-nowrap text-ds-strong">
        {value?.text ?? EMPTY}
      </p>
    </div>
  );
}

const columns = "grid grid-cols-[minmax(0,1fr)_36px_36px_46px_32px_32px_92px] items-center gap-2";

/** 감사 메일 지연·누락(FR-062·063·155): 행사별 감사 메일 건수. 행을 누르면 그 행사의 메일 초안으로 갑니다. */
function ThankYouMails({ summary }: { summary: ThankYouSummaryResult }) {
  if (!summary.ok)
    return (
      <Card title="감사 메일 지연·누락">
        <p className="text-sm text-ds-muted">{summary.message}</p>
      </Card>
    );
  const { events, total } = summary.data;
  const risky = events.filter((e) => e.due && (e.missing > 0 || e.delayed > 0)).length;
  const num = "text-right tabular-nums";
  return (
    <Card
      title="감사 메일 지연·누락"
      gap="gap-0"
      badge={risky ? <Badge tone="danger">지연·누락 행사 {risky}</Badge> : <Badge tone="brand">정상</Badge>}
    >
      <div role="table" aria-label="행사별 감사 메일 건수" className="mt-2 flex flex-col">
        <div role="row" className={`${columns} border-b border-ds-line py-1.5 text-xs text-ds-muted`}>
          <span role="columnheader">행사</span>
          <span role="columnheader" className="text-right">대상</span>
          <span role="columnheader" className="text-right">발송</span>
          <span role="columnheader" className="text-right">미발송</span>
          <span role="columnheader" className="text-right">지연</span>
          <span role="columnheader" className="text-right">누락</span>
          <span role="columnheader" className="text-right">상태</span>
        </div>
        {events.map((e) => {
          const state = rowState(e);
          return (
            <Link
              key={e.event_id}
              role="row"
              href={`/drafts?event=${e.event_id}`}
              className={`${columns} border-b border-ds-line py-2 text-sm text-ds-text hover:bg-ds-neutral`}
            >
              <span role="cell" className="truncate" title={e.name}>
                {e.event_id} {e.name}
              </span>
              <span role="cell" className={num}>{e.target}</span>
              <span role="cell" className={num}>{e.sent}</span>
              <span role="cell" className={num}>{e.unsent}</span>
              <span role="cell" className={`${num} ${e.delayed ? "text-ds-warn-600" : ""}`}>{e.delayed}</span>
              <span role="cell" className={`${num} ${e.missing ? "text-ds-danger-500" : ""}`}>{e.missing}</span>
              <span role="cell" className="flex justify-end">
                <Badge tone={state.tone}>{state.label}</Badge>
              </span>
            </Link>
          );
        })}
        <div role="row" className={`${columns} py-2 text-sm font-medium text-ds-strong`}>
          <span role="cell">합계</span>
          <span role="cell" className={num}>{total.target}</span>
          <span role="cell" className={num}>{total.sent}</span>
          <span role="cell" className={num}>{total.unsent}</span>
          <span role="cell" className={num}>{total.delayed}</span>
          <span role="cell" className={num}>{total.missing}</span>
          <span role="cell" />
        </div>
      </div>
    </Card>
  );
}

function EventChart({ data }: { data: Dashboard }) {
  const max = Math.max(1, ...data.events.map((event) => event.applications));
  // 가장 큰 신청 수를 130px로 맞춥니다.
  const height = (value: number) => Math.round((value / max) * 130);

  return (
    <Card title="행사별 신청/참석 현황">
      <div
        role="img"
        aria-label={`행사별 신청 수와 참석 수: ${data.events
          .map((e) => `${e.name} 신청 ${e.applications}, 참석 ${e.attended}`)
          .join(", ")}`}
        className="flex items-start gap-4 overflow-x-auto overflow-y-hidden"
      >
        {data.events.map((event) => (
          <div
            key={event.event_id}
            title={event.name}
            className="flex w-24 shrink-0 flex-col items-center gap-1.5"
          >
            <div className="flex h-[130px] items-end gap-[3px]">
              <span
                className="w-3.5 rounded-[3px] bg-ds-brand-50"
                style={{ height: height(event.applications) }}
              />
              <span
                className="w-3.5 rounded-[3px] bg-ds-brand-500"
                style={{ height: height(event.attended) }}
              />
            </div>
            <p className="w-full text-center text-xs break-keep wrap-anywhere text-ds-muted">
              {event.name}
            </p>
          </div>
        ))}
      </div>
      <div className="flex items-center justify-center gap-4 text-xs">
        <span className="flex items-center gap-1.5 text-ds-muted">
          <i className="size-2.5 rounded-sm bg-ds-brand-50" />
          신청
        </span>
        <span className="flex items-center gap-1.5 text-ds-muted">
          <i className="size-2.5 rounded-sm bg-ds-brand-500" />
          참석
        </span>
      </div>
    </Card>
  );
}

const BAR_COLORS = ["bg-ds-brand-500", "bg-ds-info-500", "bg-ds-warn-600"];

/** 관심사 분포(상위 3개)와 콘텐츠 기획 제안. 참가자별 관심사 분석 결과(B 파트 API)를 집계합니다. */
function Interests({ insight }: { insight: InterestInsightResult }) {
  return (
    <Card title="관심사 분포 · 콘텐츠 인사이트" className="flex-none" gap="gap-3">
      {!insight.ok ? (
        <p className="text-sm text-ds-muted">{insight.message}</p>
      ) : insight.data.topics.length === 0 ? (
        <p className="text-sm text-ds-muted">
          아직 분석된 관심사가 없습니다. 관심사·콘텐츠 화면에서 분석을 실행해 주세요.
        </p>
      ) : (
        <>
          {insight.data.topics.map((t, i) => (
            <HBar
              key={t.topic}
              label={t.topic}
              value={{
                percent: t.percent,
                text: `${t.percent}%`,
                color: BAR_COLORS[i % BAR_COLORS.length],
              }}
            />
          ))}
          {insight.data.gap && (
            <Link
              href={insight.data.gap.reason === "no_article" ? "/interests" : "/drafts?tab=custom"}
              className="text-xs font-medium text-ds-warn-600 hover:underline"
            >
              {insight.data.gap.reason === "no_article"
                ? `${insight.data.gap.topic} 관련 발행 글 없음 → 콘텐츠 기획 제안`
                : `${insight.data.gap.topic} 질문에 답하는 글 부족 → 답변이 필요한 질문 보기`}
            </Link>
          )}
          <p className="text-xs text-ds-muted">
            분류된 참가자 기록 {insight.data.total}건 기준
          </p>
        </>
      )}
    </Card>
  );
}

function Consent({ data }: { data: Dashboard }) {
  const { opted_in, unknown, opted_out } = data.consent;
  const { duplicate, unlinked, contact } = data.exceptions;
  return (
    <Card title="수신 동의 · 예외 처리" gap="gap-2.5" className="flex-none">
      <div
        role="img"
        aria-label={`동의 ${opted_in}%, 확인 필요 ${unknown}%, 미동의 ${opted_out}%`}
        className="flex h-2.5 overflow-hidden rounded bg-ds-neutral"
      >
        <i className="bg-ds-brand-500" style={{ width: `${opted_in}%` }} />
        <i className="bg-ds-warn-600" style={{ width: `${unknown}%` }} />
        <i className="bg-ds-danger-500" style={{ width: `${opted_out}%` }} />
      </div>
      <p className="text-xs whitespace-pre-wrap text-ds-muted">
        {`동의 ${opted_in}% · 확인 필요 ${unknown}% · 미동의 ${opted_out}%  |  예외: 동일인 확인 ${duplicate ?? EMPTY} · 미식별 설문 ${unlinked} · 연락처 확인 ${contact}`}
      </p>
    </Card>
  );
}
