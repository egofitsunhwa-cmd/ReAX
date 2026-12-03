"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Chip, select } from "@/components/chip";
import { button } from "@/components/ds";
import {
  articleList,
  mmdd,
  needsInterestCheck,
  summarizeTopics,
  type TopicRow,
} from "@/lib/b/aggregate";
import type { InterestRecord } from "@/lib/b/types";

import { runAnalysis } from "./actions";
import { EvidenceDrawer } from "./evidence-drawer";
import type { InterestsData } from "./data";

type Drawer = { title: string; records: InterestRecord[] } | null;


export function InterestContent({ data, canEdit }: { data: InterestsData; canEdit: boolean }) {
  const router = useRouter();
  const [eventId, setEventId] = useState(""); // "" = 전체 행사
  const [topic, setTopic] = useState<string | null>(null);
  const [drawer, setDrawer] = useState<Drawer>(null);
  const [toast, setToast] = useState("");
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 5000);
    return () => clearTimeout(t);
  }, [toast]);

  const event = data.events.find((e) => e.event_id === eventId);
  // 참석자 기준으로 집계합니다 (참석자 목록이 비어 있는 행사는 신청자 전체)
  const records = useMemo(() => {
    const present: Record<string, Set<string>> = Object.fromEntries(
      Object.entries(data.attendees).map(([id, list]) => [id, new Set(list)]),
    );
    return data.records.filter(
      (r) => (!eventId || r.event_id === eventId) && (!present[r.event_id]?.size || present[r.event_id].has(r.participant_id)),
    );
  }, [data.records, data.attendees, eventId]);

  const rows = useMemo(() => summarizeTopics(records), [records]);
  const articles = useMemo(() => articleList(data.articles, records, topic), [data.articles, records, topic]);
  async function rerun() {
    setRunning(true);
    const r = await runAnalysis(eventId);
    setRunning(false);
    setToast(r.ok ? `분석을 다시 실행했습니다 · 관심사 ${r.data.changed}건 갱신` : r.message);
    if (r.ok) router.refresh();
  }
  const toCheck = records.filter(needsInterestCheck);

  return (
    <>
      <div className="flex items-end justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">관심사·콘텐츠</h1>
          <p className="text-xs text-ds-muted">
            참가자의 관심사와 발행한 글을 봅니다
          </p>
          {/* 정상일 때는 아무 말도 하지 않고, AI 결과를 전혀 쓸 수 없을 때만 알린다 */}
          {data.ai && !data.ai.enabled && !data.ai.saved_answers && (
            <p role="note" aria-label="AI 분석 상태" className="mt-1 w-fit rounded-full bg-ds-warn-50 px-2.5 py-1 text-xs font-medium text-ds-warn-600">
              AI 꺼짐 · 규칙만으로 판단합니다
              {data.ai.rules_only_waiting ? ` (AI 확인이 필요한 결과 ${data.ai.rules_only_waiting}건)` : ""}
            </p>
          )}
        </div>
        <div className="flex items-center gap-3">
          {toCheck.length > 0 && (
            <button
              type="button"
              className="relative rounded-lg border border-ds-line px-2.5 py-[7px] text-xs font-medium"
              title="관심사 확인이 필요한 항목 보기"
              onClick={() => setDrawer({ title: "관심사 확인이 필요한 항목", records: toCheck })}
            >
              관심사 확인{" "}
              <span className="rounded-full bg-ds-danger-500 px-1.5 py-px text-[11px] text-white">{toCheck.length}</span>
            </button>
          )}
          <select
            className={select}
            aria-label="행사 선택"
            value={eventId}
            onChange={(e) => {
              setEventId(e.target.value);
              setTopic(null);
            }}
          >
            <option value="">전체 행사</option>
            {data.events.map((e) => (
              <option key={e.event_id} value={e.event_id}>
                {e.event_id} · {e.name}
              </option>
            ))}
          </select>
          {data.pending.length > 0 ? (
            <button
              type="button"
              className={button.primary}
              onClick={() => void rerun()}
              disabled={!canEdit || running}
            >
              {running ? "분석 중…" : `분석 업데이트 (${data.pending.length}명)`}
            </button>
          ) : (
            <span className="text-xs text-ds-muted">관심사 분석이 최신입니다</span>
          )}
        </div>
      </div>

      {data.pending.length > 0 && (
        <div
          role="status"
          className="rounded-[10px] bg-ds-warn-50 px-3.5 py-2.5 text-[13px] font-medium text-ds-warn-600"
        >
          새로 등록했거나 정보가 바뀐 참가자 {data.pending.length}명이 있습니다. “분석 업데이트”로 반영해 주세요.
        </div>
      )}

      <div>
        <h2 className="text-base font-bold text-ds-strong">
          관심사 분포 · {eventId ? `참석자 ${event?.attended ?? records.length}명` : `전체 행사 참석 ${records.length}건`}
        </h2>
        <p className="mt-0.5 mb-2.5 text-xs text-ds-muted">
          막대가 길수록 관심이 많은 주제입니다. 색이 있는 부분은 본인이 직접 말한 근거이고, 회색은 추정입니다. 누르면 아래 발행 글이 그 주제로 좁혀집니다.
        </p>
        <TopicBars
          rows={rows}
          selected={topic}
          onSelect={(t) => setTopic(t === topic ? null : t)}
          onReview={(t) =>
            setDrawer({
              title: `관심사 확인이 필요한 항목 · ${t}`,
              records: toCheck.filter((r) => r.primary_topic === t),
            })
          }
        />
      </div>

      <div>
        <div className="mb-2.5 flex items-center justify-between gap-3">
          <h2 className="text-base font-bold text-ds-strong">발행 글 · {articles.length}편</h2>
          <select className={select} aria-label="글 주제 선택" value={topic ?? ""} onChange={(e) => setTopic(e.target.value || null)}>
            <option value="">전체 주제</option>
            {[...new Set([...data.articles.map((a) => a.topic), ...(topic ? [topic] : [])])].sort().map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
        <ArticleTable rows={articles} />
      </div>

      {drawer && (
        <EvidenceDrawer
          title={drawer.title}
          records={drawer.records}
          names={data.names ?? {}}
          eventNames={Object.fromEntries(data.events.map((e) => [e.event_id, e.name]))}
          canEdit={canEdit}
          onClose={() => setDrawer(null)}
        />
      )}
      {toast && (
        <div
          role="status"
          className="fixed right-7 bottom-7 z-50 max-w-[420px] rounded-[10px] bg-ds-strong px-[18px] py-3 text-[13px] text-white"
        >
          {toast}
        </div>
      )}
    </>
  );
}

/** 근거 종류별 막대 색. 직접 말한 근거(질문·설문)는 색, 추정은 회색 */
const EVIDENCE = [
  { key: "byQuestion", label: "사전 질문", color: "bg-[#2a78d6]" },
  { key: "bySurvey", label: "설문", color: "bg-[#1baf7a]" },
  { key: "byInference", label: "직함·행사로 추정", color: "bg-[#c3c2b7]" },
] as const;

const BAR_COLS = "grid-cols-[168px_minmax(0,1fr)_92px_84px]";

function TopicBars({
  rows,
  selected,
  onSelect,
  onReview,
}: {
  rows: TopicRow[];
  selected: string | null;
  onSelect: (t: string) => void;
  onReview: (t: string) => void;
}) {
  if (!rows.length)
    return (
      <div className="rounded-xl border border-ds-line bg-ds-surface px-5 py-7 text-center text-[13px] text-ds-muted">
        이 행사에는 아직 분석된 관심사가 없습니다. 새 명단·설문을 올리면 자동으로 분석합니다.
      </div>
    );
  const max = Math.max(...rows.map((r) => r.count));
  const total = rows.reduce((n, r) => n + r.count, 0);
  return (
    <div className="rounded-xl border border-ds-line bg-ds-surface px-4 py-3">
      <ul aria-label="근거 범례" className="mb-2 flex flex-wrap gap-4 text-xs text-ds-text">
        {EVIDENCE.map((e) => (
          <li key={e.key} className="flex items-center gap-1.5">
            <span aria-hidden className={`size-2.5 rounded-[3px] ${e.color}`} />
            {e.label}
          </li>
        ))}
      </ul>
      <div role="table" aria-label="관심사 분포">
        {rows.map((r) => {
          const sel = r.topic === selected;
          const parts = EVIDENCE.filter((e) => r[e.key] > 0);
          return (
            <div
              key={r.topic}
              role="row"
              onClick={() => onSelect(r.topic)}
              className={`grid ${BAR_COLS} cursor-pointer items-center gap-3 rounded-lg px-2 py-2 ${sel ? "bg-ds-brand-50" : "hover:bg-gray-50"}`}
            >
              <span role="cell" className="text-[13px] font-medium text-ds-strong">
                {r.topic}
              </span>
              <span role="cell" className="min-w-0">
                <span className="flex h-3.5 gap-0.5" style={{ width: `${(r.count / max) * 100}%` }}>
                  {parts.map((e, i) => (
                    <span
                      key={e.key}
                      title={`${e.label} ${r[e.key]}`}
                      className={`h-full min-w-1 ${e.color} ${i === parts.length - 1 ? "rounded-r" : ""}`}
                      style={{ flexGrow: r[e.key], flexBasis: 0 }}
                    />
                  ))}
                </span>
                <span className="mt-1 block text-[11px] text-ds-muted">{r.basis}</span>
              </span>
              <span role="cell" className="text-right text-sm font-bold text-ds-strong">
                {r.count}
                <span className="ml-1 text-xs font-normal text-ds-muted">{Math.round((r.count / total) * 100)}%</span>
              </span>
              <span role="cell" className="text-right">
                {r.reviewCount > 0 && (
                  <button
                    type="button"
                    title="관심사 확인이 필요한 항목 보기"
                    onClick={(e) => {
                      e.stopPropagation();
                      onReview(r.topic);
                    }}
                    className="rounded-full bg-ds-warn-50 px-2 py-0.5 text-[11px] font-medium whitespace-nowrap text-ds-warn-600"
                  >
                    확인 {r.reviewCount}
                  </button>
                )}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

const ARTICLE_COLS = "grid-cols-[minmax(0,1fr)_170px_110px_90px_90px]";

function ArticleTable({ rows }: { rows: ReturnType<typeof articleList> }) {
  if (!rows.length)
    return (
      <div className="rounded-xl border border-ds-line bg-ds-surface px-5 py-7 text-center text-[13px] text-ds-muted">
        이 주제로 발행한 글이 없습니다. 맞는 글이 없으면 억지로 추천하지 않습니다.
      </div>
    );
  return (
    <div role="table" aria-label="발행 글" className="overflow-hidden rounded-xl border border-ds-line bg-ds-surface">
      <div role="row" className={`grid ${ARTICLE_COLS} h-10 items-center gap-3 bg-ds-neutral px-4 text-xs font-medium text-ds-muted`}>
        <span role="columnheader">제목</span>
        <span role="columnheader">주제</span>
        <span role="columnheader">대상 독자</span>
        <span role="columnheader">발행</span>
        <span role="columnheader">추천</span>
      </div>
      <div className="max-h-[440px] overflow-y-auto">
        {rows.map(({ article: a, excluded, recommendedCount }) => (
          <div key={a.article_id} role="row" className={`grid ${ARTICLE_COLS} min-h-11 items-center gap-3 border-t border-ds-line px-4 py-1.5 text-[13px]`}>
            <span role="cell" className="min-w-0">
              <a href={a.url} target="_blank" rel="noreferrer" className="font-medium text-ds-strong hover:underline">
                {a.title}
              </a>
              <small className="ml-2 text-xs text-ds-muted">{a.channel}</small>
            </span>
            <span role="cell" className="text-ds-text">{a.topic}</span>
            <span role="cell" className="text-ds-text">{a.audience}</span>
            <span role="cell" className="text-ds-muted">{mmdd(a.published_at)}</span>
            <span role="cell">
              {excluded ? (
                <Chip tone="neutral" title={a.status_reason ?? undefined}>제외</Chip>
              ) : recommendedCount > 0 ? (
                <Chip tone="brand">{recommendedCount}건</Chip>
              ) : (
                <span className="text-xs text-ds-muted">없음</span>
              )}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
