"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Chip, type ChipTone } from "@/components/chip";
import { button } from "@/components/ds";
import type { Role } from "@/lib/b/role";
import { IN_PROGRESS, rankOf, type Handoff, type HandoffDetail, type HandoffStatus, type Lead } from "@/lib/c/types";

import { fetchHandoffDetail, handOver, requestSalesTeam, takeCandidate } from "./actions";
import type { SalesData } from "./data";

type Tab = "handoffs" | "candidates" | "followups" | "missing";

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
}: {
  data: SalesData;
  role: Role;
  /** 참가자 상세의 '영업 인계' 버튼으로 들어오면 넘기기 창을 바로 연다 */
  initialHandOver?: Lead | null;
  /** 참가자 상세에서 넘어온 사람: 그 사람의 건만 보여 준다 */
  focus?: { participantId: string; name: string } | null;
}) {
  const router = useRouter();
  const [focused, setFocused] = useState(focus);
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<Tab>(() =>
    focus && !data.handoffs.some((h) => h.participant_id === focus.participantId) &&
    data.candidates.some((c) => c.participant_id === focus.participantId)
      ? "candidates"
      : "handoffs",
  );
  const [pending, start] = useTransition();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [handOverTarget, setHandOverTarget] = useState<Lead | null>(role !== "sales" ? initialHandOver : null);
  const [requestTarget, setRequestTarget] = useState<Handoff | null>(null);
  const [detail, setDetail] = useState<HandoffDetail | null>(null);
  const team = role !== "sales";

  const act = (fn: () => Promise<{ ok: boolean; message?: string }>, done: string) =>
    start(async () => {
      const r = await fn();
      setMessage(r.ok ? { ok: true, text: done } : { ok: false, text: r.message ?? "처리하지 못했습니다." });
      if (r.ok) {
        setHandOverTarget(null);
        setRequestTarget(null);
        router.refresh();
      }
    });

  const openDetail = (h: Handoff) =>
    start(async () => {
      const r = await fetchHandoffDetail(h.id);
      if (r.ok) setDetail(r.data);
      else setMessage({ ok: false, text: r.message });
    });

  const word = query.trim().toLowerCase();
  const match = (x: { participant_id: string; name: string | null; company?: string | null }) =>
    (!focused || x.participant_id === focused.participantId) &&
    (!word || `${x.name ?? ""} ${x.company ?? ""}`.toLowerCase().includes(word));
  const hs = data.handoffs.filter(match);
  const candidates = data.candidates.filter(match);
  const missing = data.missing?.filter(match) ?? null;
  const followUps = data.followUps.filter(match);
  const tabs: { key: Tab; label: string; n: number }[] = [
    { key: "handoffs", label: "인계 목록", n: hs.length },
    { key: "candidates", label: "영업 후보", n: candidates.length },
    { key: "followups", label: "다시 연락할 날", n: followUps.length },
    ...(missing ? [{ key: "missing" as const, label: "인계 누락", n: missing.length }] : []),
  ];

  return (
    <>
      {/* 제목 · ⑥ 매니저 판단으로 넘기기 진입 (요구사항 밖 추가, 권한정책 v0.9 §5.1) */}
      <div className="flex items-end justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">영업 인계</h1>
          <p className="text-[13px] text-ds-muted">
            정해진 조건으로 참가자를 영업팀에 넘기고, 넘긴 뒤 진행을 확인합니다
          </p>
        </div>
        {team && (
          <button type="button" className={button.primary} onClick={() => setTab("candidates")}>
            매니저 판단으로 넘기기
          </button>
        )}
      </div>

      <Kpis data={data} />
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
            {focused.name} ({focused.participantId.slice(0, 6)}) 님만 보는 중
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
              onClick={() => setTab(t.key)}
              className={`-mb-px border-b-2 px-3 pb-2.5 text-sm font-medium ${tab === t.key ? "border-ds-brand-500 text-ds-strong" : "border-transparent text-ds-muted"}`}
            >
              {t.label} <span className="text-ds-muted">{t.n}</span>
            </button>
          ))}
        </div>
        {tab === "handoffs" && (
          <HandoffTable rows={hs} team={team} busy={pending} onRequest={setRequestTarget} onHistory={openDetail} />
        )}
        {tab === "candidates" && (
          <LeadTable
            rows={candidates}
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
        {tab === "followups" && (
          <HandoffTable rows={followUps} team={team} busy={pending} onRequest={setRequestTarget} onHistory={openDetail} followUp />
        )}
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
      {detail && <DetailDialog d={detail} onClose={() => setDetail(null)} />}
    </>
  );
}

/** ① 숫자 카드: 인계 대기 · 영업 진행 중 · 완료(종료, 문의 전환) · 기한 초과 (FR-139·143) */
function Kpis({ data }: { data: SalesData }) {
  const hs = data.handoffs;
  const count = (s: HandoffStatus[]) => hs.filter((h) => s.includes(h.status)).length;
  const cards = [
    { label: "인계 대기", value: count(["인계 대기"]) },
    { label: "영업 진행 중", value: count(IN_PROGRESS) },
    { label: "완료", value: count(["종료"]), sub: data.inquiries ? `문의 ${data.inquiries.total}` : undefined },
    { label: "기한 초과", value: hs.filter((h) => h.overdue).length, danger: true, sub: "놓친 고객" },
  ];
  return (
    <div className="grid grid-cols-4 gap-3">
      {cards.map((c) => (
        <div key={c.label} role="group" aria-label={c.label} className="flex flex-col gap-1.5 rounded-xl border border-ds-line bg-ds-surface px-4 py-3.5">
          <p className="text-xs text-ds-muted">{c.label}</p>
          <p className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-ds-strong">{c.value}건</span>
            {c.sub && <span className={`text-xs ${c.danger ? "text-ds-danger-500" : "text-ds-brand-600"}`}>{c.sub}</span>}
          </p>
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
  followUp = false,
}: {
  rows: (Handoff & { follow_up_date?: string })[];
  team: boolean;
  busy: boolean;
  onRequest: (h: Handoff) => void;
  onHistory: (h: Handoff) => void;
  followUp?: boolean;
}) {
  if (!rows.length)
    return <p className="px-5 py-8 text-center text-sm text-ds-muted">{followUp ? "오늘 다시 연락할 건이 없습니다." : "인계된 고객이 없습니다."}</p>;
  return (
    <table className="w-full text-left text-[13px]">
      <thead className="text-xs text-ds-muted">
        <tr className="border-b border-ds-line">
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
            <td className="px-5 py-3">
              <p className="font-medium text-ds-strong">{h.name ?? "—"}</p>
              <p className="text-xs text-ds-muted">
                {[h.company, h.job_title].filter(Boolean).join(" · ")} · {h.event_name}
              </p>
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
              {followUp ? md(h.follow_up_date) : h.overdue ? <Chip tone="danger">초과 {md(h.due_date)}</Chip> : md(h.due_date)}
            </td>
            <td className="px-3 py-3"><Chip tone={STATUS_TONE[h.status]}>{h.status}</Chip></td>
            <td className="px-3 py-3 text-ds-muted">{md(h.status_changed_at)}</td>
            <td className="px-5 py-3 text-right whitespace-nowrap">
              <button type="button" className={button.text} disabled={busy} onClick={() => onHistory(h)}>
                상세
              </button>
              {team && !["영업팀 요청", "종료"].includes(h.status) && (
                <button type="button" className={button.secondary} disabled={busy} onClick={() => onRequest(h)}>
                  영업팀 요청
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
function LeadTable({ rows, empty, action }: { rows: Lead[]; empty: string; action: (l: Lead) => React.ReactNode }) {
  if (!rows.length) return <p className="px-5 py-8 text-center text-sm text-ds-muted">{empty}</p>;
  return (
    <table className="w-full text-left text-[13px]">
      <thead className="text-xs text-ds-muted">
        <tr className="border-b border-ds-line">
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
            <td className="px-5 py-3">
              <p className="font-medium text-ds-strong">{l.name}</p>
              <p className="text-xs text-ds-muted">
                {[l.company, l.job_title].filter(Boolean).join(" · ")} · {l.event_name}
              </p>
            </td>
            <td className="px-3 py-3">
              <div className="flex flex-wrap gap-1">
                {l.lead_types.map((t) => <Chip key={t} tone="info">{t}</Chip>)}
              </div>
            </td>
            <td className="px-3 py-3"><Chip tone={rankTone(l.priority)}>{l.priority}</Chip></td>
            <td className="max-w-[360px] px-3 py-3" title={l.basis.join("\n")}>{l.basis.join(" / ")}</td>
            <td className="px-5 py-3 text-right">{action(l)}</td>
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
          확인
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
function DetailDialog({ d, onClose }: { d: HandoffDetail; onClose: () => void }) {
  const { handoff: h, results, history } = d;
  const p = h.packet ?? {};
  const prev = p.행사?.["이전 참석"] ?? [];
  return (
    <Modal title={`${h.name} 님 인계 상세`} onClose={onClose}>
      <div className="flex flex-col gap-4">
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
            듣고 싶은 주제 {p.설문["듣고 싶은 주제"] ?? "—"} · 도입 검토 {p.설문["도입 검토"] ?? "—"} · 연락 희망{" "}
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
          <HistoryList h={h} rows={history} />
        </Section>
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
