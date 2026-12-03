// 전체 검색 결과: 상단바 검색창에서 Enter 를 누르면 옵니다.
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ds";
import { bFetch, errorText } from "@/lib/b/api";
import { getRole } from "@/lib/b/role-server";
import { draftHref, type SearchResult } from "@/lib/b/topbar";

export const metadata: Metadata = { title: "검색" };

export default function SearchPage({ searchParams }: PageProps<"/search">) {
  return (
    <Suspense fallback={<Screen><p className="text-sm text-ds-muted">검색하는 중…</p></Screen>}>
      <Loaded searchParams={searchParams} />
    </Suspense>
  );
}

function Screen({ children }: { children: React.ReactNode }) {
  return (
    <AppShell current="검색" breadcrumb="검색" eventCount={null}>
      <h1 className="text-2xl font-bold text-ds-strong">검색</h1>
      {children}
    </AppShell>
  );
}

async function Loaded({ searchParams }: { searchParams: PageProps<"/search">["searchParams"] }) {
  const params = await searchParams;
  const q = typeof params.q === "string" ? params.q : "";
  const role = await getRole();
  let result: SearchResult;
  try {
    result = await bFetch<SearchResult>("/api/search", { params: { q } });
  } catch (e) {
    return <Screen><p role="alert" className="rounded-[10px] bg-ds-danger-50 px-3.5 py-3 text-sm text-red-700">{errorText(e)}</p></Screen>;
  }
  if (result.too_short)
    return <Screen><p className="text-sm text-ds-muted">검색어를 두 글자 이상 입력해 주십시오. 참가자(이름·회사·직함·이메일), 행사, 메일 제목·받는 사람을 찾습니다.</p></Screen>;
  const { participants, events, mails } = result;
  const total = participants.total + events.total + mails.total;
  return (
    <Screen>
      <p className="text-xs text-ds-muted">
        “{result.query}” 검색 결과 {total}건{role === "sales" ? " · 영업팀장은 넘겨받은 참가자만 검색합니다" : ""}
      </p>
      {total === 0 && <p className="text-sm text-ds-muted">일치하는 항목이 없습니다.</p>}
      <Section title="참가자" total={participants.total} shown={participants.items.length}>
        {participants.items.map((p) => (
          <Row key={p.participant_id} href={`/participants/${p.participant_id}`} title={role === "sales" ? p.name : `${p.name} (${p.participant_id.slice(0, 6)})`} /* C: 영업팀장에게 ID 조각 숨김 (김선화 확인 필요) */
            detail={`${[p.company, p.job_title].filter(Boolean).join(" · ")} · ${p.email} · 참석 ${p.attended}/${p.events}회 · 최근 ${p.last_event}`} />
        ))}
      </Section>
      <Section title="행사" total={events.total} shown={events.items.length}>
        {events.items.map((e) => (
          <Row key={e.event_id} href={`/drafts?event=${e.event_id}`} title={`${e.event_id} ${e.name}`} detail={`${e.event_date} · ${e.event_type} · 누르면 이 행사의 메일 초안`} />
        ))}
      </Section>
      <Section title="메일" total={mails.total} shown={mails.items.length}>
        {mails.items.map((m) => (
          <Row key={m.draft_id} href={draftHref(m)} title={m.subject}
            detail={`${m.kind_label} · ${m.recipient} · ${m.event_id ?? m.issue_date ?? ""}`}
            tag={m.sent ? "보냄(가상)" : m.approved ? "승인됨" : m.status === "needs_answer" ? "답변 필요" : m.status === "blocked" ? "제한" : "승인 전"} />
        ))}
      </Section>
    </Screen>
  );
}

function Section({ title, total, shown, children }: { title: string; total: number; shown: number; children: React.ReactNode }) {
  if (!total) return null;
  return (
    <section aria-label={title} className="rounded-xl border border-ds-line bg-ds-surface p-5">
      <h2 className="text-base font-bold text-ds-strong">
        {title} {total}
        {total > shown && <span className="ml-2 text-xs font-normal text-ds-muted">앞의 {shown}건만 표시 · 검색어를 더 구체적으로</span>}
      </h2>
      <ul className="mt-2">{children}</ul>
    </section>
  );
}

function Row({ href, title, detail, tag }: { href: string; title: string; detail: string; tag?: string }) {
  return (
    <li className="border-b border-ds-line last:border-0">
      <Link href={href} className="flex items-center gap-3 py-2.5 hover:bg-ds-neutral">
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="truncate text-sm font-medium text-ds-strong">{title}</span>
          <span className="truncate text-xs text-ds-muted">{detail}</span>
        </span>
        {tag && <Badge>{tag}</Badge>}
      </Link>
    </li>
  );
}
