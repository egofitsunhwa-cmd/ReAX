// Figma "O-10 영업 인계" (행사 후속 관리 AX - 화면 설계). C 파트(한지원) — 요구사항 번호는 각 영역 주석에 둔다.
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { getRole } from "@/lib/b/role-server";
import type { Lead } from "@/lib/c/types";

import { getParticipant } from "../participants/[participantId]/detail";
import { loadSales, type SalesData } from "./data";
import { SalesHandoffs, type Tab, type View } from "./sales-handoffs";

const TABS: Tab[] = ["handoffs", "candidates", "followups", "missing"];
const VIEWS: View[] = ["인계 대기", "진행 중", "종료", "기한 초과", "영업팀 요청", "결과 도착"];

export const metadata: Metadata = { title: "영업 인계" };

export default function SalesPage({ searchParams }: PageProps<"/sales">) {
  return (
    <Suspense fallback={<Screen />}>
      <LoadedScreen searchParams={searchParams} />
    </Suspense>
  );
}

async function LoadedScreen({ searchParams }: { searchParams: PageProps<"/sales">["searchParams"] }) {
  const query = await searchParams;
  const role = await getRole();
  const result = await loadSales(role);
  if (!result.ok) {
    return (
      <Screen>
        <p role="alert" className="rounded-[10px] bg-ds-danger-50 px-3.5 py-3 text-sm text-red-700">
          {result.message}
        </p>
      </Screen>
    );
  }
  const pid = typeof query.handover === "string" ? query.handover : "";
  const eid = typeof query.event === "string" ? query.event : "";
  const initial = role !== "sales" && pid && eid ? await handOverTarget(result.data, pid, eid) : null;
  const focus = pid ? await focusOn(result.data, pid) : null;
  const tab = TABS.find((t) => t === query.tab); // C: ?tab= 으로 탭 바로 열기 (상단 알림·참가자 상세에서)
  const view = VIEWS.find((v) => v === query.view); // C: ?view= 으로 그 상태만 (상단 알림)
  return (
    <Screen>
      <SalesHandoffs key={`${pid}:${eid}`} data={result.data} role={role} initialHandOver={initial} focus={focus} initialTab={tab} initialView={view} />
    </Screen>
  );
}

/** 참가자 상세에서 넘어온 경우: 그 사람만 보이게 하고, 어디에 있는지(인계 목록·영업 후보) 알려 준다. */
async function focusOn(data: SalesData, pid: string): Promise<{ participantId: string; name: string } | null> {
  const known = [...data.handoffs, ...data.candidates, ...(data.missing ?? [])].find((x) => x.participant_id === pid);
  const name = known?.name ?? (await getParticipant(pid).catch(() => null))?.name;
  return name ? { participantId: pid, name } : null;
}

/** 참가자 상세의 '영업 인계' 버튼으로 들어온 경우 (매니저 판단 넘기기). 이미 넘어간 사람은 창을 열지 않는다. */
async function handOverTarget(data: SalesData, pid: string, eid: string): Promise<Lead | null> {
  if (data.handoffs.some((h) => h.participant_id === pid && h.event_id === eid)) return null;
  const known = [...data.candidates, ...(data.missing ?? [])].find((l) => l.participant_id === pid && l.event_id === eid);
  if (known) return known;
  const person = await getParticipant(pid).catch(() => null);
  if (!person) return null;
  return {
    participant_id: pid, event_id: eid, event_name: "", name: person.name,
    company: person.company_name_normalized ?? "", job_title: person.job_title,
    lead_types: [], priority: "5순위", basis: [],
  };
}

function Screen({ children }: { children?: React.ReactNode }) {
  return (
    <AppShell current="영업 인계" breadcrumb="영업 / 영업 인계" eventCount={null}>
      {children}
    </AppShell>
  );
}
