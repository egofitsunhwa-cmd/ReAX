// Figma 노드 12:2 "H-01 대시보드"
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { Badge, button, Caret } from "@/components/ds";

import { type Dashboard, loadDashboard } from "./dashboard-data";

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
  const data = await loadDashboard();
  return (
    <Screen eventCount={data.events.length} today={data.today}>
      <Kpis data={data} />
      <div className="flex items-start gap-4">
        <Approvals />
        <ThankYouMails />
      </div>
      <div className="flex items-start gap-4">
        <EventChart data={data} />
        <div className="flex w-[520px] shrink-0 flex-col gap-4">
          <Interests />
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
      <div className="flex items-end gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">대시보드</h1>
          <p className="text-xs text-ds-muted">
            행사 후속 관리 현황 · 기준일 {today ?? EMPTY} (시연 기준일 변경 가능)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" className={button.secondary}>
            최근 30일 <Caret />
          </button>
          <button type="button" className={button.primary}>
            리포트 내보내기
          </button>
        </div>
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

function Kpis({ data }: { data: Dashboard }) {
  // 후속 연락과 영업 리드는 아직 집계할 데이터가 없습니다.
  const items = [
    ["진행 중 행사", `${data.events.length}건`],
    ["누적 참석자", `${data.attended.toLocaleString("ko-KR")}명`],
    ["후속 연락 완료율", EMPTY],
    ["영업 리드", EMPTY],
  ];
  return (
    <div className="flex items-center gap-4">
      {items.map(([label, value]) => (
        <dl
          key={label}
          className="flex min-w-0 flex-1 flex-col gap-1.5 rounded-xl border border-ds-line bg-ds-surface px-5 py-4 whitespace-nowrap"
        >
          <dt className="text-xs text-ds-muted">{label}</dt>
          <dd className="text-2xl font-bold text-ds-strong">{value}</dd>
        </dl>
      ))}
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
        승인 큐로 이동 →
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
      <p className="w-24 shrink-0 text-xs text-ds-text">{label}</p>
      <div className="h-2 w-[220px] shrink-0 overflow-hidden rounded bg-ds-neutral">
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

/** 메일 초안·승인 기능이 없어 준수율과 목록은 비어 있습니다. */
function ThankYouMails() {
  return (
    <Card title="감사 메일 지연·누락" badge={<Badge>{EMPTY}</Badge>}>
      <HBar label="다음 날 오전" />
      <HBar label="맞춤 연락 3영업일" />
      <p className="border-b border-ds-line py-2.5 text-sm text-ds-muted">
        {EMPTY}
      </p>
    </Card>
  );
}

function EventChart({ data }: { data: Dashboard }) {
  const max = Math.max(1, ...data.events.map((event) => event.applications));
  // 가장 큰 신청 수를 130px로 맞춥니다.
  const height = (value: number) => Math.round((value / max) * 130);

  return (
    <Card title="행사별 신청·참석·영업 문의">
      <div
        role="img"
        aria-label={`행사별 신청 수와 참석 수: ${data.events
          .map((e) => `${e.event_id} 신청 ${e.applications}, 참석 ${e.attended}`)
          .join(", ")}`}
        className="flex h-[150px] items-end gap-[22px] overflow-hidden"
      >
        {data.events.map((event) => (
          <div
            key={event.event_id}
            title={event.name}
            className="flex shrink-0 flex-col items-center gap-1.5"
          >
            <div className="flex items-end gap-[3px]">
              <span
                className="w-3.5 rounded-[3px] bg-ds-brand-50"
                style={{ height: height(event.applications) }}
              />
              <span
                className="w-3.5 rounded-[3px] bg-ds-brand-500"
                style={{ height: height(event.attended) }}
              />
            </div>
            <p className="text-xs whitespace-nowrap text-ds-muted">
              {event.event_id}
            </p>
          </div>
        ))}
      </div>
      <div className="flex items-center gap-4 text-xs">
        <span className="flex items-center gap-1.5 text-ds-muted">
          <i className="size-2.5 rounded-sm bg-ds-brand-50" />
          신청
        </span>
        <span className="flex items-center gap-1.5 text-ds-muted">
          <i className="size-2.5 rounded-sm bg-ds-brand-500" />
          참석
        </span>
        <span className="font-medium whitespace-nowrap text-ds-strong">
          영업 문의 {EMPTY}
        </span>
      </div>
    </Card>
  );
}

/** 관심사 분석 결과가 없어 분포와 기획 제안은 비어 있습니다. */
function Interests() {
  return (
    <Card title="관심사 분포 · 콘텐츠 인사이트" className="flex-none">
      <p className="text-sm text-ds-muted">{EMPTY}</p>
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
