"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Chip, type ChipTone } from "@/components/chip";
import { button } from "@/components/ds";
import type { Role } from "@/lib/b/role";
import {
  ADOPTION_LABEL,
  CONTACT_METHODS,
  IN_PROGRESS,
  NEEDS_FOLLOW_UP,
  OUTCOME_TO_STATUS,
  OUTCOMES,
  rankOf,
  type FollowUp,
  type Handoff,
  type HandoffDetail,
  type HandoffStatus,
  type Lead,
  type Outcome,
  type ResultInput,
} from "@/lib/c/types";

import {
  addResult,
  fetchHandoffDetail,
  handOver,
  requestSalesTeam,
  requestSalesTeamMany,
  takeCandidate,
  takeCandidates,
} from "./actions";
import type { SalesData } from "./data";
import { useAutoRefresh } from "./use-auto-refresh";

export type Tab = "handoffs" | "candidates" | "followups" | "missing";

const STATUS_TONE: Record<HandoffStatus, ChipTone> = {
  "인계 대기": "warn",
  "연락 완료": "info",
  "견적 요청": "violet",
  "미팅 확정": "brand",
  보류: "neutral",
  종료: "neutral",
  "영업팀 요청": "danger",
};

const md = (iso: string | null | undefined) => (iso ? iso.slice(5, 10).replace("-", ".") : "—");

function rankTone(priority: string): ChipTone {
  const r = rankOf(priority);
  return r <= 2 ? "danger" : r <= 4 ? "warn" : "neutral";
}

export function SalesHandoffs({
  data,
  role,
  initialHandOver = null,
  focus = null,
  initialTab,
  initialView,
}: {
  data: SalesData;
  role: Role;
  /** 참가자 상세의 '영업 인계' 버튼으로 들어오면 넘기기 창을 바로 연다 */
  initialHandOver?: Lead | null;
  /** 참가자 상세에서 넘어온 사람: 그 사람의 건만 보여 준다 */
  focus?: { participantId: string; name: string } | null;
  /** ?tab= 으로 들어오면 그 탭을 연다 (상단 알림 '다시 연락할 날' 등) */
  initialTab?: Tab;
  /** ?view= 으로 들어오면 인계 목록을 그 상태만 걸러 연다 (상단 알림 '영업팀 요청'·'영업 결과 도착') */
  initialView?: View;
}) {
  const router = useRouter();
  useAutoRefresh(); // 다른 사람이 맡기·결과 입력한 것이 30초 안에 보이게 (화면 점검 12-03)
  const [focused, setFocused] = useState(focus);
  const [query, setQuery] = useState("");
  // ?tab= 은 그 역할에 있는 탭만 (영업팀장에게는 '인계 누락' 탭이 없다)
  const askedTab = initialTab === "missing" && !data.missing ? undefined : initialTab;
  const [tab, setTab] = useState<Tab>(() =>
    askedTab ??
    (focus && !data.handoffs.some((h) => h.participant_id === focus.participantId) &&
    data.candidates.some((c) => c.participant_id === focus.participantId)
      ? "candidates"
      : "handoffs"),
  );
  // 이미 이 화면에 있을 때 상단 알림 등으로 ?tab= 만 바뀌면 화면이 새로 만들어지지 않으므로, 바뀐 탭으로 옮긴다
  const [seenTab, setSeenTab] = useState(askedTab);
  if (askedTab !== seenTab) {
    setSeenTab(askedTab);
    if (askedTab) setTab(askedTab);
  }
  const [pending, start] = useTransition();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [handOverTarget, setHandOverTarget] = useState<Lead | null>(role !== "sales" ? initialHandOver : null);
  const [requestTarget, setRequestTarget] = useState<Handoff | null>(null);
  const [detail, setDetail] = useState<HandoffDetail | null>(null);
  const [resultTarget, setResultTarget] = useState<Handoff | null>(null);
  // 거르기 (화면 점검 12-03): 행사 · 상태, 숫자 카드를 누르면 그 상태만 (이름·회사 검색은 main 검색칸)
  const [filter, setFilter] = useState<Filter>({ event: "", view: initialView ?? "" });
  // 이미 이 화면에 있을 때 알림으로 ?view= 만 바뀌면, 인계 목록 탭으로 옮기고 그 상태로 거른다
  const [seenView, setSeenView] = useState(initialView);
  if (initialView !== seenView) {
    setSeenView(initialView);
    if (initialView) {
      setFilter((f) => ({ ...f, view: initialView }));
      setTab("handoffs");
    }
  }
  const team = role !== "sales";
  /** 영업팀장만 연락 결과를 적는다 (FR-140·176). 매니저·본부장에게는 버튼을 주지 않는다 */
  const onResult = team ? undefined : setResultTarget;
  // 체크박스 일괄 처리 — 매니저·본부장은 인계 목록에서 '영업팀 요청', 영업팀장은 영업 후보에서 '맡기'
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [bulkRequest, setBulkRequest] = useState(false);
  const toggle = (k: string) =>
    setPicked((p) => {
      const n = new Set(p);
      if (n.has(k)) n.delete(k);
      else n.add(k);
      return n;
    });
  const runMany = (fn: () => Promise<{ ok: true; data: { done: number; failed: string[] } } | { ok: false; message: string }>, verb: string) =>
    start(async () => {
      const r = await fn();
      if (!r.ok) {
        setMessage({ ok: false, text: r.message });
        return;
      }
      const { done, failed } = r.data;
      setMessage(
        failed.length
          ? { ok: false, text: `${done}건 ${verb}, ${failed.length}건 실패: ${failed[0]}` }
          : { ok: true, text: `${done}건 ${verb}.` },
      );
      setPicked(new Set());
      setBulkRequest(false);
      router.refresh();
    });

  const act = (fn: () => Promise<{ ok: boolean; message?: string }>, done: string) =>
    start(async () => {
      const r = await fn();
      setMessage(r.ok ? { ok: true, text: done } : { ok: false, text: r.message ?? "처리하지 못했습니다." });
      if (r.ok) {
        setHandOverTarget(null);
        setRequestTarget(null);
        setResultTarget(null);
        router.refresh();
      }
    });

  // 어느 줄의 상세를 불러오는 중인지 — 그 줄 버튼에 '불러오는 중…' (플로우 점검 12-03)
  const [loadingId, setLoadingId] = useState<number | null>(null);
  const openDetail = (h: Handoff) => {
    setLoadingId(h.id);
    start(async () => {
      const r = await fetchHandoffDetail(h.id);
      setLoadingId(null);
      if (r.ok) setDetail(r.data);
      else setMessage({ ok: false, text: r.message });
    });
  };

  const word = query.trim().toLowerCase();
  const match = (x: { participant_id: string; name: string | null; company?: string | null }) =>
    (!focused || x.participant_id === focused.participantId) &&
    (!word || `${x.name ?? ""} ${x.company ?? ""}`.toLowerCase().includes(word));
  const hs = data.handoffs.filter((h) => match(h) && inEvent(h, filter) && matchesView(h, filter.view));
  const candidates = data.candidates.filter((l) => match(l) && inEvent(l, filter));
  const missing = data.missing?.filter((l) => match(l) && inEvent(l, filter)) ?? null;
  const followUps = data.followUps.filter((h) => match(h) && inEvent(h, filter));
  // 다시 연락할 날: 오늘까지 / 예정 (플로우 점검 12-03 — 앞으로 잡힌 날도 보이게)
  const isDue = (f: FollowUp) => f.due ?? (!data.today || f.follow_up_date <= data.today);
  const dueNow = followUps.filter(isDue);
  const upcoming = followUps.filter((f) => !isDue(f));
  // 같은 사람의 다른 행사 건 — 행사마다 따로 나와도 서로 알 수 있게 (플로우 점검 12-03)
  const byPerson = new Map<string, Handoff[]>();
  for (const h of data.handoffs) byPerson.set(h.participant_id, [...(byPerson.get(h.participant_id) ?? []), h]);
  const eventNames = [...new Set([...data.handoffs, ...data.candidates].map((r) => r.event_name).filter(Boolean))] as string[];
  // 고르기는 지금 화면에 보이는(검색·이 사람만 보기로 거른) 줄만 대상
  const handoffSel: Selection | undefined = team
    ? { keys: hsKeys(hs), picked, toggle, setAll: (ks, on) => setPicked(on ? new Set(ks) : new Set()) }
    : undefined;
  const leadSel: Selection | undefined = team
    ? undefined
    : { keys: candidates.map(leadKey), picked, toggle, setAll: (ks, on) => setPicked(on ? new Set(ks) : new Set()) };
  // 지금 고를 수 있는 줄만 대상 — 자동 새로고침 등으로 '종료'·'영업팀 요청'이 된 줄은 체크가 남아 있어도 빼고 보낸다
  const canPick = new Set(handoffSel?.keys ?? []);
  const pickedHandoffs = hs.filter((h) => picked.has(handoffKey(h)) && canPick.has(handoffKey(h)));
  const pickedLeads = candidates.filter((l) => picked.has(leadKey(l)));
  const pickedCount = tab === "candidates" ? pickedLeads.length : pickedHandoffs.length;
  const tabs: { key: Tab; label: string; n: number }[] = [
    { key: "handoffs", label: "인계 목록", n: hs.length },
    { key: "candidates", label: "영업 후보", n: candidates.length },
    { key: "followups", label: "다시 연락할 날", n: dueNow.length },
    ...(missing ? [{ key: "missing" as const, label: "인계 누락", n: missing.length }] : []),
  ];

  return (
    <>
      {/* 제목 · ⑥ 매니저 판단으로 넘기기 진입 (요구사항 밖 추가, 권한정책 v0.9 §5.1) */}
      <div className="flex items-end justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">영업 인계</h1>
          <p className="text-[13px] text-ds-muted">
            {team
              ? "정해진 조건으로 참가자를 영업팀에 넘기고, 넘긴 뒤 진행을 확인합니다"
              : "넘겨받은 고객에게 연락하고 결과를 남깁니다. 영업 후보는 '맡기'를 누르면 넘어옵니다"}
          </p>
        </div>
        {team && (
          <button type="button" className={button.primary} onClick={() => setTab("candidates")}>
            매니저 판단으로 넘기기
          </button>
        )}
      </div>

      <Kpis
        data={data}
        active={filter.view}
        onPick={(view) => {
          setFilter((f) => ({ ...f, view: f.view === view ? "" : view }));
          setTab("handoffs");
        }}
      />
      <RoleBanner role={role} />

      {message && (
        <p
          role={message.ok ? "status" : "alert"}
          className={`rounded-[10px] px-3.5 py-3 text-sm ${message.ok ? "bg-ds-brand-50 text-ds-brand-600" : "bg-ds-danger-50 text-red-700"}`}
        >
          {message.text}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search"
          aria-label="영업 인계 검색"
          placeholder="이름, 회사 검색"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="h-9 w-80 rounded-full border border-ds-line bg-ds-surface px-3.5 text-[13px] shadow-sm placeholder:text-ds-muted focus:border-ds-brand-500 focus:outline-none"
        />
        {focused && (
          <p role="status" className="flex items-center gap-2 rounded-full bg-ds-brand-50 px-3 py-1.5 text-xs font-medium text-ds-brand-600">
            {focused.name} 님만 보는 중
            {data.handoffs.some((h) => h.participant_id === focused.participantId) ? " · 이미 영업팀에 넘어간 건이 있습니다" : ""}
            <button type="button" className="underline" onClick={() => setFocused(null)}>전체 보기</button>
          </p>
        )}
      </div>

      <section className="flex flex-col rounded-xl border border-ds-line bg-ds-surface">
        <div role="tablist" aria-label="영업 인계 보기" className="flex gap-1 border-b border-ds-line px-4 pt-3">
          {tabs.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={tab === t.key}
              onClick={() => {
                setTab(t.key);
                setPicked(new Set());
              }}
              className={`-mb-px border-b-2 px-3 pb-2.5 text-sm font-medium ${tab === t.key ? "border-ds-brand-500 text-ds-strong" : "border-transparent text-ds-muted"}`}
            >
              {t.label} <span className="text-ds-muted">{t.n}</span>
            </button>
          ))}
        </div>
        <FilterBar filter={filter} onChange={setFilter} events={eventNames} showView={tab === "handoffs"} />
        {pickedCount > 0 && (
          <div role="region" aria-label="고른 건 한 번에" className="flex items-center gap-3 border-b border-ds-line bg-ds-brand-50 px-5 py-2.5 text-[13px]">
            <span className="font-medium text-ds-strong">{pickedCount}건 고름</span>
            {tab === "handoffs" && team && (
              <button type="button" className={button.primary} disabled={pending} onClick={() => setBulkRequest(true)}>
                고른 {pickedHandoffs.length}건 영업팀 요청
              </button>
            )}
            {tab === "candidates" && !team && (
              <button
                type="button"
                className={button.primary}
                disabled={pending}
                onClick={() =>
                  runMany(
                    () => takeCandidates(pickedLeads.map((l) => ({ participantId: l.participant_id, eventId: l.event_id }))),
                    "맡았습니다",
                  )
                }
              >
                고른 {pickedLeads.length}명 맡기
              </button>
            )}
            <button type="button" className={button.text} onClick={() => setPicked(new Set())}>
              선택 풀기
            </button>
          </div>
        )}
        {tab === "handoffs" && (
          <HandoffTable rows={hs} team={team} busy={pending} loadingId={loadingId} others={byPerson} onRequest={setRequestTarget} onHistory={openDetail} onResult={onResult} sel={handoffSel} />
        )}
        {tab === "candidates" && (
          <LeadTable
            rows={candidates}
            sel={leadSel}
            others={byPerson}
            empty="영업 후보가 없습니다."
            action={(l) =>
              team ? (
                <button type="button" className={button.secondary} disabled={pending} onClick={() => setHandOverTarget(l)}>
                  넘기기
                </button>
              ) : (
                <button
                  type="button"
                  className={button.primary}
                  disabled={pending}
                  onClick={() => act(() => takeCandidate(l.participant_id, l.event_id), `${l.name} 님을 맡았습니다.`)}
                >
                  맡기
                </button>
              )
            }
          />
        )}
        {tab === "followups" &&
          ([
            ["오늘까지", dueNow, "오늘까지 다시 연락할 건이 없습니다."],
            ["예정", upcoming, "앞으로 잡힌 다시 연락할 날이 없습니다."],
          ] as const).map(([label, rows, empty]) => (
            <div key={label} role="region" aria-label={`다시 연락할 날 ${label}`}>
              <h3 className="border-b border-ds-line bg-ds-canvas px-5 py-2 text-xs font-bold text-ds-muted">
                {label} {rows.length}건
              </h3>
              <HandoffTable
                rows={rows}
                team={team}
                busy={pending}
                loadingId={loadingId}
                others={byPerson}
                onRequest={setRequestTarget}
                onHistory={openDetail}
                onResult={onResult}
                followUp
                empty={empty}
              />
            </div>
          ))}
        {tab === "missing" && missing && (
          <LeadTable
            rows={missing ?? []}
            empty="인계 누락이 없습니다. 바로 인계 조건에 맞는 사람은 모두 넘어갔습니다."
            action={(l) => (
              <button type="button" className={button.secondary} disabled={pending} onClick={() => setHandOverTarget(l)}>
                넘기기
              </button>
            )}
          />
        )}
      </section>

      <Inquiries report={data.inquiries} />

      {handOverTarget && (
        <ReasonDialog
          title={`${handOverTarget.name} 님을 영업팀에 넘기기`}
          hint="조건에 맞지 않아도 넘길 수 있습니다. 넘긴 건은 '영업팀 요청'으로 표시됩니다."
          label="넘기는 이유"
          required
          busy={pending}
          onClose={() => setHandOverTarget(null)}
          onSubmit={(reason) =>
            act(
              () => handOver(handOverTarget.participant_id, handOverTarget.event_id, reason),
              `${handOverTarget.name} 님을 영업팀에 넘겼습니다.`,
            )
          }
        />
      )}
      {bulkRequest && (
        <ReasonDialog
          title={`고른 ${pickedHandoffs.length}건 영업팀 요청`}
          hint="고른 건 모두에 같은 한 줄 메모로 '영업팀 요청'을 붙입니다. 영업팀이 상태를 바꾸면 풀립니다."
          label="한 줄 메모 (선택)"
          busy={pending}
          onClose={() => setBulkRequest(false)}
          onSubmit={(note) => runMany(() => requestSalesTeamMany(pickedHandoffs.map((h) => h.id), note), "영업팀에 요청했습니다")}
        />
      )}
      {requestTarget && (
        <ReasonDialog
          title={`${requestTarget.name} 님 영업팀 요청`}
          hint="영업팀이 놓친 건에 '영업팀 요청'을 붙입니다. 영업팀이 상태를 바꾸면 풀립니다."
          label="한 줄 메모 (선택)"
          busy={pending}
          onClose={() => setRequestTarget(null)}
          onSubmit={(note) => act(() => requestSalesTeam(requestTarget.id, note), "영업팀에 요청했습니다.")}
        />
      )}
      {resultTarget && (
        <ResultDialog
          h={resultTarget}
          asOf={data.today}
          busy={pending}
          onClose={() => setResultTarget(null)}
          onSubmit={(input) =>
            act(
              () => addResult(resultTarget.id, input),
              `${resultTarget.name} 님 연락 결과를 저장했습니다. 상태: ${OUTCOME_TO_STATUS[input.outcome]}`,
            )
          }
        />
      )}
      {detail && (
        <DetailDialog
          d={detail}
          team={team}
          onClose={() => setDetail(null)}
          onResult={
            onResult && detail.handoff.status !== "종료"
              ? () => {
                  setResultTarget(detail.handoff);
                  setDetail(null);
                }
              : undefined
          }
        />
      )}
    </>
  );
}

/** ① 숫자 카드: 인계 대기 · 영업 진행 중 · 완료(종료, 문의 전환) · 기한 초과 (FR-139·143) */
function Kpis({ data, active, onPick }: { data: SalesData; active: View; onPick: (v: View) => void }) {
  const hs = data.handoffs;
  const count = (s: HandoffStatus[]) => hs.filter((h) => s.includes(h.status)).length;
  const cards = [
    { label: "인계 대기", view: "인계 대기" as View, value: count(["인계 대기"]) },
    // 영업팀이 아직 손대지 않은 요청 — 진행 중과 따로 센다 (대시보드 '대응' 숫자와 맞춤, 플로우 점검 12-03)
    { label: "영업팀 요청", view: "영업팀 요청" as View, value: count(["영업팀 요청"]), sub: "아직 안 받음" },
    { label: "영업 진행 중", view: "진행 중" as View, value: count(IN_PROGRESS) },
    { label: "완료", view: "종료" as View, value: count(["종료"]), sub: data.inquiries ? `문의 ${data.inquiries.total}` : undefined },
    { label: "기한 초과", view: "기한 초과" as View, value: hs.filter((h) => h.overdue).length, danger: true, sub: "놓친 고객" },
  ];
  return (
    <div className="grid grid-cols-5 gap-3">
      {cards.map((c) => (
        <div
          key={c.label}
          role="group"
          aria-label={c.label}
          className={`rounded-xl border bg-ds-surface ${active === c.view ? "border-ds-brand-500 ring-1 ring-ds-brand-500" : "border-ds-line"}`}
        >
          <button
            type="button"
            aria-pressed={active === c.view}
            title={`${c.label}만 보기`}
            onClick={() => onPick(c.view)}
            className="flex w-full flex-col gap-1.5 px-4 py-3.5 text-left"
          >
          <p className="text-xs text-ds-muted">{c.label}</p>
          <p className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-ds-strong">{c.value}건</span>
            {c.sub && <span className={`text-xs ${c.danger ? "text-ds-danger-500" : "text-ds-brand-600"}`}>{c.sub}</span>}
          </p>
          </button>
        </div>
      ))}
    </div>
  );
}

/** ⑤ 권한 안내 (FR-140·144, 권한정책 v0.9 §5.3) */
function RoleBanner({ role }: { role: Role }) {
  const text =
    role === "sales"
      ? "넘겨받은 고객의 연락과 진행 상태는 영업팀이 맡습니다. 영업 후보는 '맡기'를 누르면 넘어옵니다."
      : "연락 결과 입력은 영업팀장만 가능합니다. 행사팀은 진행 상태·마지막으로 바꾼 날·한 줄 메모를 보고, 놓친 건에 '영업팀 요청'을 붙일 수 있습니다.";
  return (
    <p className="flex items-center gap-2 rounded-[10px] bg-ds-warn-50 px-3.5 py-3 text-[13px] text-ds-text">
      <Chip tone="warn">권한</Chip>
      {text}
    </p>
  );
}

/** ② 인계 목록 — 유형·우선순위·근거·기한·상태 (FR-126~138·141·143·214) */
function HandoffTable({
  rows,
  team,
  busy,
  onRequest,
  onHistory,
  onResult,
  followUp = false,
  sel,
  loadingId = null,
  others,
  empty,
}: {
  rows: (Handoff & { follow_up_date?: string })[];
  team: boolean;
  busy: boolean;
  /** 상세를 불러오는 중인 줄 */
  loadingId?: number | null;
  /** 같은 사람의 인계 건 전부 (participant_id → 건) */
  others?: Map<string, Handoff[]>;
  empty?: string;
  onRequest: (h: Handoff) => void;
  onHistory: (h: Handoff) => void;
  /** 영업팀장에게만 넘긴다 */
  onResult?: (h: Handoff) => void;
  followUp?: boolean;
  sel?: Selection;
}) {
  if (!rows.length)
    return <p className="px-5 py-8 text-center text-sm text-ds-muted">{empty ?? (followUp ? "다시 연락할 건이 없습니다." : "인계된 고객이 없습니다.")}</p>;
  return (
    <table className="w-full text-left text-[13px]">
      <thead className="text-xs text-ds-muted">
        <tr className="border-b border-ds-line">
          {sel && <SelectAllCell sel={sel} />}
          <th className="px-5 py-2.5 font-medium">참가자</th>
          <th className="px-3 py-2.5 font-medium">리드 유형</th>
          <th className="px-3 py-2.5 font-medium">우선순위</th>
          <th className="px-3 py-2.5 font-medium">인계 근거</th>
          <th className="px-3 py-2.5 font-medium">{followUp ? "다시 연락할 날" : "기한"}</th>
          <th className="px-3 py-2.5 font-medium">상태</th>
          <th className="px-3 py-2.5 font-medium">마지막 변경</th>
          <th className="px-5 py-2.5 font-medium" />
        </tr>
      </thead>
      <tbody>
        {rows.map((h) => (
          <tr key={h.id} className={`border-b border-ds-line last:border-0 ${h.overdue ? "bg-ds-danger-50/40" : ""}`}>
            {sel && <SelectCell sel={sel} k={handoffKey(h)} label={h.name ?? ""} />}
            <td className="px-5 py-3">
              <PersonLink id={h.participant_id} name={h.name ?? "—"} />
              <p className="text-xs text-ds-muted">
                {[h.company, h.job_title].filter(Boolean).join(" · ")} · {h.event_name}
              </p>
              <OtherCases list={others?.get(h.participant_id)} self={h.id} />
            </td>
            <td className="px-3 py-3">
              <div className="flex flex-wrap gap-1">
                {h.lead_types.map((t) => (
                  <Chip key={t} tone={t === "매니저 판단" ? "teal" : "info"}>{t}</Chip>
                ))}
              </div>
            </td>
            <td className="px-3 py-3"><Chip tone={rankTone(h.priority)}>{h.priority}</Chip></td>
            <td className="max-w-[280px] px-3 py-3 text-ds-text" title={(h.basis ?? []).join("\n")}>
              {(h.basis ?? [])[0] ?? "—"}
              {(h.basis?.length ?? 0) > 1 && <span className="text-ds-muted"> 외 {h.basis!.length - 1}</span>}
            </td>
            <td className="px-3 py-3">
              {followUp ? (
                md(h.follow_up_date)
              ) : h.overdue ? (
                <Chip tone="danger">{md(h.due_date)} · {h.overdue_days ? `${h.overdue_days}일 초과` : "초과"}</Chip>
              ) : h.next_contact ? (
                <span title="다시 연락할 날">다시 연락 {md(h.next_contact)}</span>
              ) : (
                md(h.due_date)
              )}
            </td>
            <td className="px-3 py-3"><Chip tone={STATUS_TONE[h.status]}>{h.status}</Chip></td>
            <td className="px-3 py-3 text-ds-muted">{md(h.status_changed_at)}</td>
            <td className="px-5 py-3 text-right whitespace-nowrap [&>button+button]:ml-2">
              <button type="button" className={button.secondary} disabled={busy} onClick={() => onHistory(h)}>
                {loadingId === h.id ? "불러오는 중…" : "상세"}
              </button>
              {team && h.status === "인계 대기" && (
                <button type="button" className={button.secondary} disabled={busy} onClick={() => onRequest(h)}>
                  영업팀 요청
                </button>
              )}
              {onResult && h.status !== "종료" && (
                <button type="button" className={button.primary} disabled={busy} onClick={() => onResult(h)}>
                  결과 입력
                </button>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** 영업 후보·인계 누락 — 순위·근거 (FR-129·130·131·132·134·135·143) */
function LeadTable({
  rows,
  empty,
  action,
  sel,
  others,
}: {
  rows: Lead[];
  empty: string;
  action: (l: Lead) => React.ReactNode;
  sel?: Selection;
  /** 이미 인계된 사람 표시용 (participant_id → 인계 건) */
  others?: Map<string, Handoff[]>;
}) {
  if (!rows.length) return <p className="px-5 py-8 text-center text-sm text-ds-muted">{empty}</p>;
  return (
    <table className="w-full text-left text-[13px]">
      <thead className="text-xs text-ds-muted">
        <tr className="border-b border-ds-line">
          {sel && <SelectAllCell sel={sel} />}
          <th className="px-5 py-2.5 font-medium">참가자</th>
          <th className="px-3 py-2.5 font-medium">리드 유형</th>
          <th className="px-3 py-2.5 font-medium">우선순위</th>
          <th className="px-3 py-2.5 font-medium">근거</th>
          <th className="px-5 py-2.5 font-medium" />
        </tr>
      </thead>
      <tbody>
        {rows.map((l) => (
          <tr key={`${l.participant_id}-${l.event_id}`} className="border-b border-ds-line last:border-0">
            {sel && <SelectCell sel={sel} k={leadKey(l)} label={l.name} />}
            <td className="px-5 py-3">
              <PersonLink id={l.participant_id} name={l.name} />
              <p className="text-xs text-ds-muted">
                {[l.company, l.job_title].filter(Boolean).join(" · ")} · {l.event_name}
              </p>
              <OtherCases list={others?.get(l.participant_id)} lead />
            </td>
            <td className="px-3 py-3">
              <div className="flex flex-wrap gap-1">
                {l.lead_types.map((t) => <Chip key={t} tone="info">{t}</Chip>)}
              </div>
            </td>
            <td className="px-3 py-3"><Chip tone={rankTone(l.priority)}>{l.priority}</Chip></td>
            <td className="max-w-[360px] px-3 py-3" title={l.basis.join("\n")}>{l.basis.join(" / ")}</td>
            <td className="px-5 py-3 text-right whitespace-nowrap">{action(l)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** ③ 영업 문의 실적 (행사 연결) — FR-145~147 */
function Inquiries({ report }: { report: SalesData["inquiries"] }) {
  return (
    <section aria-label="영업 문의 실적" className="flex flex-col gap-3 rounded-xl border border-ds-line bg-ds-surface px-5 py-4">
      <h2 className="text-[15px] font-bold text-ds-strong">영업 문의 실적 (행사 연결)</h2>
      {!report ? (
        <p className="text-sm text-ds-muted">문의 실적을 불러오지 못했습니다.</p>
      ) : (
        <dl className="flex gap-10 text-[13px]">
          <div>
            <dt className="text-xs text-ds-muted">영업 문의 (견적·미팅만)</dt>
            <dd className="text-base font-bold text-ds-strong">{report.total}건</dd>
          </div>
          <div>
            <dt className="text-xs text-ds-muted">회사</dt>
            <dd className="text-base font-bold text-ds-strong">{report.companies}곳</dd>
          </div>
          <div>
            <dt className="text-xs text-ds-muted">행사 연결 (문의일 이전 마지막 참석 행사)</dt>
            <dd className="text-sm font-medium text-ds-strong">
              {report.by_event.length ? report.by_event.map((e) => `${e.event_name} ${e.inquiries}`).join(" · ") : "—"}
            </dd>
          </div>
        </dl>
      )}
    </section>
  );
}

function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <>
      <div className="fixed inset-0 z-40 bg-ds-strong/35" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="fixed top-1/2 left-1/2 z-[41] flex max-h-[86vh] w-[520px] max-w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-xl bg-ds-surface shadow-[0_16px_48px_rgba(0,0,0,0.2)]"
      >
        <div className="flex items-center justify-between border-b border-ds-line px-5 py-[18px]">
          <h3 className="text-base font-bold text-ds-strong">{title}</h3>
          <button type="button" onClick={onClose} aria-label="닫기" className="text-[22px] leading-none text-ds-muted">×</button>
        </div>
        <div className="overflow-auto px-5 py-4">{children}</div>
      </div>
    </>
  );
}

function ReasonDialog({
  title,
  hint,
  label,
  required = false,
  busy,
  onClose,
  onSubmit,
}: {
  title: string;
  hint: string;
  label: string;
  required?: boolean;
  busy: boolean;
  onClose: () => void;
  onSubmit: (text: string) => void;
}) {
  const [text, setText] = useState("");
  return (
    <Modal title={title} onClose={onClose}>
      <p className="mb-3 text-[13px] text-ds-muted">{hint}</p>
      <label className="flex flex-col gap-1.5 text-[13px] font-medium text-ds-strong">
        {label}
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={3}
          maxLength={200}
          className="rounded-lg border border-ds-line px-3 py-2 text-sm font-normal"
        />
      </label>
      <div className="mt-4 flex justify-end gap-2">
        <button type="button" className={button.secondary} onClick={onClose}>취소</button>
        <button
          type="button"
          className={button.primary}
          disabled={busy || (required && !text.trim())}
          onClick={() => onSubmit(text)}
        >
          {busy ? "처리 중…" : "확인"}
        </button>
      </div>
    </Modal>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-1.5">
      <h4 className="text-xs font-bold text-ds-muted">{title}</h4>
      <div className="text-[13px] text-ds-text">{children}</div>
    </section>
  );
}

/** 인계 상세 — FR-138 전달 묶음(행사·질문·누가 어떤 답·설문·관심사·과거 연락·근거), FR-144 연락 결과(역할별), FR-141 상태 이력 */
function DetailDialog({ d, team, onClose, onResult }: { d: HandoffDetail; team: boolean; onClose: () => void; onResult?: () => void }) {
  const { handoff: h, results, history } = d;
  const p = h.packet ?? {};
  const prev = p.행사?.["이전 참석"] ?? [];
  return (
    <Modal title={`${h.name} 님 인계 상세`} onClose={onClose}>
      <div className="flex flex-col gap-4">
        <nav aria-label="관련 화면" className="flex flex-wrap gap-3 text-[13px]">
          <Link href={`/participants/${h.participant_id}`} className="font-medium text-ds-brand-600 hover:underline">
            참가자 상세 열기 →
          </Link>
          {/* 메일 초안 화면은 영업팀장이 들어갈 수 없어 매니저·본부장에게만 (플로우 점검 12-03) */}
          {team && (
            <Link href={`/drafts?event=${h.event_id}`} className="font-medium text-ds-brand-600 hover:underline">
              이 행사 메일 보기 →
            </Link>
          )}
        </nav>
        {!team && (
          <Section title="연락처">
            <dl className="grid grid-cols-[56px_1fr] gap-y-1">
              <dt className="text-ds-muted">이메일</dt>
              <dd>{p.참가자?.이메일 || "명단에 없음"}</dd>
              <dt className="text-ds-muted">전화</dt>
              {/* 행사 명단(가상데이터 01_참가자명단)에 전화번호 칸이 없어 받을 수 없습니다 */}
              <dd className="text-ds-muted">연락처 없음 · 행사 명단에 전화번호가 없습니다</dd>
            </dl>
          </Section>
        )}
        <Section title="참가자 · 행사">
          {[p.참가자?.회사, p.참가자?.직함].filter(Boolean).join(" · ")} · {p.행사?.행사명} ({md(p.행사?.개최일)})
          <br />
          이전 참석: {prev.length ? `${prev.join(", ")} (이번 포함 ${prev.length + 1}회)` : "없음"}
        </Section>
        <Section title="인계 근거">
          <ul className="list-disc pl-4">{(p["인계 근거"] ?? h.basis ?? []).map((b) => <li key={b}>{b}</li>)}</ul>
        </Section>
        <Section title="사전 질문 · 누가 어떤 답">
          {p.질문 ?? "질문 없음"}
          {p.답변 && (
            <p className="mt-1 text-ds-muted">
              답: {p.답변.내용} ({p.답변["현장 답변"] ? `현장 ${p.답변["현장 답변"]}` : p.답변.작성})
            </p>
          )}
        </Section>
        {p.설문 && (
          <Section title="설문">
            듣고 싶은 주제 {p.설문["듣고 싶은 주제"] ?? "—"} · 도입 검토{" "}
            {p.설문["도입 검토"] ? (ADOPTION_LABEL[p.설문["도입 검토"]] ?? p.설문["도입 검토"]) : "—"} · 연락 희망{" "}
            {p.설문["연락 희망"] ? "예" : "아니오"}
          </Section>
        )}
        {p.관심사 && <Section title="관심사">{p.관심사.대표}</Section>}
        <Section title="과거 연락 · 현장 메모">
          {(p["과거 연락"] ?? []).length ? (
            <ul className="flex flex-col gap-1">
              {(p["과거 연락"] ?? []).map((c, i) => (
                <li key={i}>
                  {md(c.contacted_at)} · {c.source} · {c.memo}
                  {c.result ? ` → ${c.result}` : ""}
                </li>
              ))}
            </ul>
          ) : (
            "없음"
          )}
        </Section>
        <Section title={`영업 연락 결과 (${results.length})`}>
          {results.length ? (
            <ul className="flex flex-col gap-1">
              {results.map((r) => (
                <li key={r.id}>
                  {md(r.contacted_at)} · {r.outcome} → {r.status_after} · {r.recorded_by}
                  {r.memo ? ` · ${r.memo}` : ""}
                  {r.promise_text ? ` · 약속: ${r.promise_text} (${md(r.promise_due)})` : ""}
                </li>
              ))}
            </ul>
          ) : (
            "아직 없음"
          )}
        </Section>
        <Section title="상태 이력">
          {h.status === "영업팀 요청" && h.status_note && !history.some((c) => c.to === "영업팀 요청") && (
            <p className="mb-2 rounded-lg bg-ds-danger-50 px-3.5 py-2.5 text-[13px] text-ds-text">영업팀 요청 · {h.status_note}</p>
          )}
          <HistoryList h={h} rows={history} />
        </Section>
        {onResult && (
          <div className="flex justify-end">
            <button type="button" className={button.primary} onClick={onResult}>
              연락 결과 입력
            </button>
          </div>
        )}
      </div>
    </Modal>
  );
}

/** FR-141 상태 변경 이력 (누가·언제·이전→새, 종료 이유·보류 날짜) */
function HistoryList({ h, rows }: { h: Handoff; rows: HandoffDetail["history"] }) {
  return (
    <>
      {!rows.length ? (
        <p className="text-sm text-ds-muted">아직 상태가 바뀐 적이 없습니다 ({h.status}).</p>
      ) : (
        <ol className="flex flex-col gap-2.5 text-[13px]">
          {rows.map((c, i) => (
            <li key={i} className="rounded-lg bg-ds-canvas px-3.5 py-2.5">
              <p className="font-medium text-ds-strong">
                {c.from} → {c.to}
                {c.follow_up_date && <span className="text-ds-muted"> · 다시 연락 {md(c.follow_up_date)}</span>}
              </p>
              <p className="text-xs text-ds-muted">
                {c.changed_at.slice(0, 16).replace("T", " ")} · {c.changed_by}
                {c.note ? ` · ${c.note}` : ""}
              </p>
            </li>
          ))}
        </ol>
      )}
    </>
  );
}

const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

const field = "rounded-lg border border-ds-line px-3 py-2 text-sm font-normal";
const fieldLabel = "flex flex-col gap-1.5 text-[13px] font-medium text-ds-strong";

/** 영업팀장 연락 결과 입력 (FR-140·141) — 결과를 고르면 바뀔 상태를 미리 보여 주고,
 *  종료(진행 안 함)는 이유, 보류(다음 분기 재연락)는 다시 연락할 날이 있어야 저장된다. */
function ResultDialog({
  h,
  asOf,
  busy,
  onClose,
  onSubmit,
}: {
  h: Handoff;
  /** 서버 기준 오늘 — 시연 기준일과 맞추려고 브라우저 날짜보다 먼저 쓴다 */
  asOf?: string;
  busy: boolean;
  onClose: () => void;
  onSubmit: (input: ResultInput) => void;
}) {
  const [outcome, setOutcome] = useState<Outcome | "">("");
  const [contactedAt, setContactedAt] = useState(() => asOf ?? today());
  const [method, setMethod] = useState<string>(CONTACT_METHODS[0]);
  const [memo, setMemo] = useState("");
  const [followUp, setFollowUp] = useState("");
  const next = outcome ? OUTCOME_TO_STATUS[outcome] : null;
  const needReason = next === "종료";
  // 다시 연락할 날: 회신 없음·다음 분기 재연락은 필수, 진행 안 함은 없음, 나머지(견적·미팅 등)는 다음 할 일 날짜로 선택 (플로우 점검 12-03)
  const needDate = next === "보류" || (!!outcome && NEEDS_FOLLOW_UP.includes(outcome));
  const askDate = !!outcome && next !== "종료";
  const missing = !outcome
    ? "결과를 골라 주십시오"
    : !contactedAt
      ? "연락한 날을 적어 주십시오"
      : needReason && !memo.trim()
        ? "종료하는 이유를 적어 주십시오"
        : needDate && !followUp
          ? "다시 연락할 날을 적어 주십시오"
          : followUp && askDate && followUp < contactedAt
            ? "다시 연락할 날은 연락한 날이나 그 뒤여야 합니다"
            : null;
  return (
    <Modal title={`${h.name} 님 연락 결과 입력`} onClose={onClose}>
      <p className="mb-3 flex flex-wrap items-center gap-1.5 text-[13px] text-ds-muted">
        {[h.company, h.event_name].filter(Boolean).join(" · ")} · 지금 상태 <Chip tone={STATUS_TONE[h.status]}>{h.status}</Chip>
      </p>
      <div className="flex flex-col gap-3.5">
        <fieldset>
          <legend className="mb-1.5 text-[13px] font-medium text-ds-strong">결과</legend>
          <div className="flex flex-wrap gap-1.5">
            {OUTCOMES.map((o) => (
              <label
                key={o}
                className={`cursor-pointer rounded-full border px-3 py-1.5 text-[13px] ${outcome === o ? "border-ds-brand-500 bg-ds-brand-50 font-medium text-ds-brand-600" : "border-ds-line text-ds-text"}`}
              >
                <input type="radio" name="outcome" value={o} checked={outcome === o} onChange={() => setOutcome(o)} className="sr-only" />
                {o}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid grid-cols-2 gap-3">
          <label className={fieldLabel}>
            연락한 날
            <input type="date" value={contactedAt} onChange={(e) => setContactedAt(e.target.value)} className={field} />
          </label>
          <label className={fieldLabel}>
            방법
            <select value={method} onChange={(e) => setMethod(e.target.value)} className={field}>
              {CONTACT_METHODS.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
        </div>
        {askDate && (
          <label className={fieldLabel}>
            {needDate ? "다시 연락할 날 (필수)" : "다음 할 일 날짜 (선택)"}
            <input type="date" value={followUp} min={contactedAt} onChange={(e) => setFollowUp(e.target.value)} className={field} />
            <span className="text-xs font-normal text-ds-muted">
              {outcome === "회신 없음" ? "회신이 없으면 끝난 것이 아닙니다. " : ""}그날 &apos;다시 연락할 날&apos; 탭에 다시 올라옵니다.
            </span>
          </label>
        )}
        <label className={fieldLabel}>
          {needReason ? "종료 이유 (필수)" : "메모 (선택)"}
          <textarea value={memo} onChange={(e) => setMemo(e.target.value)} rows={3} maxLength={500} className={field} />
          <span className="text-xs font-normal text-ds-muted">메모는 영업팀만 봅니다. 행사팀에는 상태와 바꾼 날만 보입니다.</span>
        </label>
        {next && (
          <p role="status" className="flex flex-wrap items-center gap-1.5 rounded-[10px] bg-ds-canvas px-3.5 py-2.5 text-[13px] text-ds-text">
            저장하면 상태 <Chip tone={STATUS_TONE[h.status]}>{h.status}</Chip> → <Chip tone={STATUS_TONE[next]}>{next}</Chip>
            {next === "견적 요청" || next === "미팅 확정" ? " · 영업 문의 실적에 1건 기록" : ""}
          </p>
        )}
      </div>
      <div className="mt-4 flex items-center justify-end gap-2">
        {missing && <span className="mr-auto text-xs text-ds-muted">{missing}</span>}
        <button type="button" className={button.secondary} onClick={onClose}>
          취소
        </button>
        <button
          type="button"
          className={button.primary}
          disabled={busy || !!missing}
          onClick={() =>
            outcome &&
            onSubmit({ outcome, contacted_at: contactedAt, method, memo, ...(askDate && followUp ? { follow_up_date: followUp } : {}) })
          }
        >
          {busy ? "저장 중…" : "저장"}
        </button>
      </div>
    </Modal>
  );
}

/** 같은 사람의 다른 행사 건 (플로우 점검 12-03) — 행사마다 따로 나와도 이미 진행·종료된 건을 알 수 있게.
 *  영업 후보 줄(lead)에서는 이미 인계된 건 전부를 보여 준다. */
function OtherCases({ list, self, lead = false }: { list?: Handoff[]; self?: number; lead?: boolean }) {
  const rest = (list ?? []).filter((o) => o.id !== self);
  if (!rest.length) return null;
  return (
    <p className="mt-0.5 text-xs text-ds-warn-600">
      {lead ? "이미 인계됨" : "다른 행사 건"}:{" "}
      {rest.map((o) => `${o.event_name ?? o.event_id} ${o.status}${o.status_changed_at ? ` ${md(o.status_changed_at)}` : ""}`).join(" · ")}
    </p>
  );
}

/** 이름을 누르면 참가자 상세로 (끊긴 연결 잇기) */
function PersonLink({ id, name }: { id: string; name: string }) {
  return (
    <Link href={`/participants/${id}`} className="font-medium text-ds-strong hover:text-ds-brand-600 hover:underline">
      {name}
    </Link>
  );
}

/** 체크박스 일괄 처리 (화면 점검 12-03) — keys 는 고를 수 있는 줄만 */
type Selection = {
  keys: string[];
  picked: Set<string>;
  toggle: (k: string) => void;
  setAll: (keys: string[], on: boolean) => void;
};

const handoffKey = (h: Handoff) => `h${h.id}`;
const leadKey = (l: Lead) => `${l.participant_id}|${l.event_id}`;
/** 이미 '영업팀 요청'이거나 종료된 건은 고를 수 없다 */
const hsKeys = (rows: Handoff[]) => rows.filter((h) => h.status === "인계 대기").map(handoffKey); // 영업팀 요청은 인계 대기 건에만 (플로우 점검 12-03)

function SelectAllCell({ sel }: { sel: Selection }) {
  const all = sel.keys.length > 0 && sel.keys.every((k) => sel.picked.has(k));
  return (
    <th className="w-10 py-2.5 pl-5">
      <input
        type="checkbox"
        aria-label="모두 고르기"
        checked={all}
        disabled={!sel.keys.length}
        onChange={() => sel.setAll(sel.keys, !all)}
      />
    </th>
  );
}

function SelectCell({ sel, k, label }: { sel: Selection; k: string; label: string }) {
  const can = sel.keys.includes(k);
  return (
    <td className="w-10 py-3 pl-5">
      <input
        type="checkbox"
        aria-label={`${label} 고르기`}
        checked={sel.picked.has(k)}
        disabled={!can}
        onChange={() => sel.toggle(k)}
      />
    </td>
  );
}

/** 거르기 (화면 점검 12-03). '영업팀 요청'·'결과 도착'은 상단 알림에서 ?view= 로 들어온다 (12-03 마무리) */
export type View = "" | "인계 대기" | "진행 중" | "종료" | "기한 초과" | "영업팀 요청" | "결과 도착";
type Filter = { event: string; view: View };

function inEvent(r: { event_name: string | null }, f: Filter): boolean {
  return !f.event || r.event_name === f.event;
}

function matchesView(h: Handoff, v: View): boolean {
  if (v === "인계 대기" || v === "종료" || v === "영업팀 요청") return h.status === v;
  if (v === "결과 도착") return !!h.result_new;
  if (v === "진행 중") return IN_PROGRESS.includes(h.status);
  if (v === "기한 초과") return h.overdue;
  return true;
}

const VIEWS: { value: View; label: string }[] = [
  { value: "", label: "모든 상태" },
  { value: "인계 대기", label: "인계 대기" },
  { value: "진행 중", label: "영업 진행 중" },
  { value: "종료", label: "완료(종료)" },
  { value: "기한 초과", label: "기한 초과" },
  { value: "영업팀 요청", label: "영업팀 요청" },
  { value: "결과 도착", label: "결과 도착(최근 7일)" },
];

function FilterBar({
  filter,
  onChange,
  events,
  showView,
}: {
  filter: Filter;
  onChange: (f: Filter) => void;
  events: string[];
  showView: boolean;
}) {
  const box = "rounded-lg border border-ds-line bg-ds-surface px-2.5 py-1.5 text-[13px]";
  const any = filter.event || filter.view;
  return (
    <div role="search" aria-label="영업 인계 거르기" className="flex flex-wrap items-center gap-2 border-b border-ds-line px-5 py-2.5">
      <select aria-label="행사" value={filter.event} onChange={(e) => onChange({ ...filter, event: e.target.value })} className={box}>
        <option value="">모든 행사</option>
        {events.map((e) => (
          <option key={e}>{e}</option>
        ))}
      </select>
      {showView && (
        <select aria-label="상태" value={filter.view} onChange={(e) => onChange({ ...filter, view: e.target.value as View })} className={box}>
          {VIEWS.map((v) => (
            <option key={v.value} value={v.value}>
              {v.label}
            </option>
          ))}
        </select>
      )}
      {any && (
        <button type="button" className={button.text} onClick={() => onChange({ event: "", view: "" })}>
          거르기 풀기
        </button>
      )}
    </div>
  );
}
