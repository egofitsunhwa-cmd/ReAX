// Figma 노드 14:217 "H-05 참가자 상세"
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { Badge, button } from "@/components/ds";
import { type EventDetail, getEvents } from "@/lib/api";
import { getRole } from "@/lib/b/role-server";
import type { ContactHistory } from "@/lib/b/types";
import { type LeadSignal, loadLeadSignal } from "@/lib/c/lead-signal";

import { InterestCard } from "./interest-card";
import { loadProfileBundle } from "./profile-data";
import { buildSummary } from "./summary";
import { SummaryCard } from "./summary-card";
import {
  ATTENDANCE,
  eventNames,
  CONSENT,
  consentHistory,
  getParticipant,
  type ParticipantDetail,
  timeline,
} from "./detail";

const EMPTY = "—";

export const metadata: Metadata = { title: "참가자 상세" };

export default function ParticipantPage({
  params,
}: PageProps<"/participants/[participantId]">) {
  return (
    <Suspense
      fallback={
        <AppShell
          current="참가자"
          breadcrumb="참가자 / 참가자 목록"
          eventCount={null}
        >
          <p className="text-sm text-ds-muted">불러오는 중…</p>
        </AppShell>
      }
    >
      {params.then(({ participantId }) => (
        <LoadedScreen id={participantId} />
      ))}
    </Suspense>
  );
}

async function LoadedScreen({ id }: { id: string }) {
  const [person, events, role] = await Promise.all([getParticipant(id), getEvents(), getRole()]);
  if (person === null) notFound();
  const bundle = await loadProfileBundle(person.participant_id, role !== "sales");
  const profile = bundle.profile.ok ? bundle.profile.data : null;
  const history = bundle.history.ok ? bundle.history.data : null;
  const notice = !bundle.profile.ok && !bundle.profile.missing ? bundle.profile.message : undefined;
  // C(한지원): 영업 신호 카드 — 인계됐으면 인계 건, 아니면 참석한 행사의 영업 후보 (FR-126·135)
  const signal = await loadLeadSignal(person.participant_id, attendedEventIds(person, events));

  return (
    <AppShell
      current="참가자"
      breadcrumb={`참가자 / 참가자 목록 / ${person.name}`}
      eventCount={events.length}
    >
      <div className="flex items-end gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">{person.name}</h1>
          <p className="text-xs text-ds-muted">
            통합 프로필 · 프로필 ID {person.participant_id.slice(0, 8)} · 동일인{" "}
            {person.merged_profile_count}건 병합
          </p>
        </div>
        <div className="flex items-center gap-2">
          {/* C(한지원): 현장 메모 화면은 영업팀장이 들어갈 수 없어 매니저·본부장에게만 (플로우 점검 12-03, 이예림 확인 필요) */}
          {role !== "sales" && (
            <Link
              href={`/field-notes?participant=${person.participant_id}`}
              className={button.secondary}
            >
              메모 추가
            </Link>
          )}
          {/* C(한지원): 매니저 판단으로 넘기기 — 가장 최근에 실제로 참석한 행사 기준 (권한정책 v0.9 §5.1).
              영업팀장은 넘기는 쪽이 아니라 영업 인계 화면에서 '맡기'를 누른다 */}
          {/* C(한지원): 이미 넘어간 사람이면 넘기기 대신 영업 인계 화면에서 그 사람 건 보기 — 영업팀장도 (이예림 확인 필요) */}
          {signal?.stage === "인계" ? (
            <Link href={`/sales?handover=${person.participant_id}`} className={button.secondary}>
              영업 인계 보기
            </Link>
          ) : (
            role !== "sales" && (
              <Link href={salesHandOverHref(person, events)} className={button.primary}>
                영업 인계
              </Link>
            )
          )}
        </div>
      </div>

      <div className="flex items-start gap-4">
        <div className="flex w-[340px] shrink-0 flex-col gap-4">
          <Profile person={person} />
          <History person={person} />
        </div>
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <div className="flex items-start gap-4">
            <InterestCard
              profile={profile}
              message={bundle.profile.ok ? "" : bundle.profile.message}
              records={bundle.records}
              topics={bundle.topics}
              canEdit={role !== "sales"}
              eventNames={eventNames(person)}
            />
            <SummaryCard lines={buildSummary(person, profile, history, bundle.records)} notice={notice} canAnswer={role !== "sales"} />
          </div>
          <div className="flex items-start gap-4">
            <Timeline person={person} mails={history?.mails} />
            <Lead person={person} signal={signal} />
          </div>
        </div>
      </div>
    </AppShell>
  );
}

const card =
  "flex min-w-0 flex-1 flex-col rounded-xl border border-ds-line bg-ds-surface p-5";

function Card({
  title,
  action,
  gap = "gap-3.5",
  children,
}: {
  title: string;
  action?: React.ReactNode;
  gap?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={`${card} ${gap}`}>
      <div className="flex items-center gap-2">
        <h2 className="min-w-0 flex-1 text-base font-bold text-ds-strong">
          {title}
        </h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <dl className="flex items-start gap-3">
      <dt className="w-[84px] shrink-0 text-xs text-ds-muted">{label}</dt>
      <dd className="min-w-0 flex-1 text-sm break-words">{value}</dd>
    </dl>
  );
}

function Profile({ person }: { person: ParticipantDetail }) {
  const affiliation = [person.company_name_normalized, person.job_title]
    .filter(Boolean)
    .join(" · ");
  const consent = person.current_consent
    ? CONSENT[person.current_consent]
    : null;

  return (
    <section className="flex flex-col gap-3.5 rounded-xl border border-ds-line bg-ds-surface p-5">
      <div className="flex items-center gap-3">
        <span className="size-8 shrink-0 rounded-full bg-ds-neutral" />
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="truncate text-lg font-bold text-ds-strong">
            {person.name}
          </p>
          <p className="truncate text-xs text-ds-muted">
            {affiliation || EMPTY}
          </p>
        </div>
      </div>
      <Field label="이메일" value={person.email} />
      {/* C(한지원): 행사 명단에 전화번호 칸이 없어 '—' 대신 이유를 보인다 (플로우 점검 12-03, 이예림 확인 필요) */}
      <Field label="연락처" value="전화번호 없음 · 행사 명단에 없습니다" />
      <Field label="담당자" value="정하람" />
      <div className="flex flex-col gap-2 rounded-lg bg-ds-neutral p-3">
        <div className="flex items-center gap-2">
          <p className="flex-1 text-xs font-medium">수신 동의</p>
          <Badge tone={consent?.tone}>
            {consent ? `${consent.label} (최신)` : EMPTY}
          </Badge>
        </div>
        <p className="text-xs text-ds-muted">{consentHistory(person)}</p>
      </div>
    </section>
  );
}

function Item({
  title,
  detail,
  note,
  children,
}: {
  title: string;
  detail: string;
  note?: string;
  children: React.ReactNode;
}) {
  return (
    <li
      title={note}
      className="flex items-center gap-3 border-b border-ds-line py-2.5"
    >
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <p className="truncate text-sm font-medium text-ds-strong">{title}</p>
        <p className="truncate text-xs text-ds-muted">{detail}</p>
      </div>
      {children}
    </li>
  );
}

function History({ person }: { person: ParticipantDetail }) {
  return (
    <section className="flex flex-col gap-1 rounded-xl border border-ds-line bg-ds-surface p-5">
      <h2 className="text-base font-bold text-ds-strong">
        참여 이력 {person.participations.length}회
      </h2>
      <ul className="flex flex-col gap-1">
        {person.participations.map((p) => {
          const status = ATTENDANCE[p.attendance_status];
          return (
            <Item
              key={p.participation_id}
              title={p.event_name}
              detail={`${p.event_date.replaceAll("-", ".")} · ${status.label}`}
            >
              <Badge tone={status.tone}>{status.label}</Badge>
            </Item>
          );
        })}
      </ul>
    </section>
  );
}

function Timeline({ person, mails }: { person: ParticipantDetail; mails?: ContactHistory["mails"] }) {
  const items = timeline(person, mails);
  return (
    <Card title="타임라인 · 메일·회신 이력" gap="gap-0.5">
      {items.length === 0 ? (
        <p className="py-2.5 text-sm text-ds-muted">{EMPTY}</p>
      ) : (
        <ul className="flex flex-col gap-0.5">
          {items.map((item) => (
            <Item
              key={item.id}
              title={item.title}
              detail={item.detail}
              note={item.note}
            >
              <Badge tone={item.tag.tone}>{item.tag.label}</Badge>
            </Item>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** 영업 판단 규칙이 아직 없어 참석 횟수만 채웁니다. */
function Lead({ person, signal }: { person: ParticipantDetail; signal: LeadSignal | null }) {
  const attended = person.participations.filter(
    (p) => p.attendance_status === "attended",
  ).length;
  return (
    <Card
      title="영업 신호"
      action={<Badge tone={signal?.stage === "인계" ? "danger" : signal ? "warn" : "neutral"}>
        {signal ? `${signal.stage} · ${signal.priority}` : EMPTY}
      </Badge>}
    >
      <Field label="리드 유형" value={signal?.lead_types.join(", ") || EMPTY} />
      <Field label="인계 근거" value={signal?.basis[0] ?? EMPTY} />
      <Field label="인계 기한" value={signal?.due_date ?? EMPTY} />
      <Field label="재참석" value={`${attended}회 참석 · ${signal?.status ?? EMPTY}`} />
      {signal && (/* C(한지원): 영업 인계 화면에서 이 사람만 보기 (이예림 확인 필요) */
        <Link
          href={`/sales?handover=${person.participant_id}`}
          className="text-[13px] font-medium text-ds-brand-600 hover:underline"
        >
          {signal.stage === "인계" ? "영업 인계에서 보기 →" : "영업 후보에서 보기 →"}
        </Link>
      )}
    </Card>
  );
}

/** C(한지원): 실제로 참석한 행사 아이디 (행사 이름으로 맞춤) */
function attendedEventIds(person: ParticipantDetail, events: EventDetail[]): string[] {
  const byName = new Map(events.map((e) => [e.name, e.event_id]));
  return person.participations
    .filter((p) => p.attendance_status === "attended")
    .map((p) => byName.get(p.event_name))
    .filter((x): x is string => !!x);
}

/** C(한지원): 영업 인계 화면에서 매니저 판단 넘기기 창을 연다 — 가장 최근에 실제로 참석한 행사 기준 */
function salesHandOverHref(person: ParticipantDetail, events: EventDetail[]): string {
  const byName = new Map(events.map((e) => [e.name, e.event_id]));
  const latest = [...person.participations]
    .filter((p) => p.attendance_status === "attended" && byName.has(p.event_name))
    .sort((a, b) => b.event_date.localeCompare(a.event_date))[0];
  const q = new URLSearchParams({ handover: person.participant_id });
  if (latest) q.set("event", byName.get(latest.event_name)!);
  return `/sales?${q}`;
}
