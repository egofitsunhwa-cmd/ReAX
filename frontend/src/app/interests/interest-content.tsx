"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Chip, select, type ChipTone } from "@/components/chip";
import { button } from "@/components/ds";
import {
  UNCLASSIFIED,
  articleRows,
  mmdd,
  questionGroups,
  summarizeTopics,
  type Judgement,
  type QuestionGroup,
  type TopicRow,
} from "@/lib/b/aggregate";
import type { InterestRecord, Unmet } from "@/lib/b/types";

import { runAnalysis } from "./actions";
import { AnswerDraftCard } from "./answer-draft-card";
import { EvidenceDrawer } from "./evidence-drawer";
import type { InterestsData } from "./data";

type Drawer = { title: string; records: InterestRecord[] } | null;

const TOPIC_TONES: ChipTone[] = ["info", "warn", "violet", "teal"];
const JUDGE: Record<Judgement, { label: string; tone: ChipTone }> = {
  confirmed: { label: "확정", tone: "brand" },
  estimated: { label: "추정", tone: "warn" },
  needs_check: { label: "확인 필요", tone: "neutral" },
};

export function InterestContent({
  data,
  canEdit,
  isHead,
}: {
  data: InterestsData;
  canEdit: boolean;
  isHead: boolean;
}) {
  const router = useRouter();
  const [eventId, setEventId] = useState(data.events[0]?.event_id ?? "");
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
  // 참석자 기준으로 집계합니다 (참석자 목록이 비어 있으면 신청자 전체)
  const records = useMemo(() => {
    const present = new Set(data.attendees[eventId] ?? []);
    return data.records.filter(
      (r) =>
        r.event_id === eventId && (present.size === 0 || present.has(r.participant_id)),
    );
  }, [data.records, data.attendees, eventId]);

  const rows = useMemo(() => summarizeTopics(records), [records]);
  const current =
    topic && rows.some((r) => r.topic === topic) ? topic : (rows[0]?.topic ?? null);
  const topicRecords = useMemo(
    () => records.filter((r) => r.primary_topic === current),
    [records, current],
  );
  const articles = useMemo(
    () => (current ? articleRows(current, records, data.articles) : []),
    [current, records, data.articles],
  );
  const groups = useMemo(() => questionGroups(topicRecords), [topicRecords]);
  const topicNames = useMemo(
    () =>
      [...new Set([...rows.map((r) => r.topic), ...data.articles.map((a) => a.topic)])]
        .filter((t) => t !== UNCLASSIFIED)
        .sort(),
    [rows, data.articles],
  );

  async function rerun() {
    setRunning(true);
    const r = await runAnalysis(eventId);
    setRunning(false);
    setToast(r.ok ? `분석을 다시 실행했습니다 · 관심사 ${r.data.changed}건 갱신` : r.message);
    if (r.ok) router.refresh();
  }
  const changed = (message: string) => {
    setDrawer(null);
    setToast(message);
    router.refresh();
  };
  const openQuestion = (g: QuestionGroup) =>
    setDrawer({ title: `근거 보기 · “${g.question}”`, records: g.records });
  const reviewCount = records.filter((r) => r.needs_review).length;

  return (
    <>
      <div className="flex items-end justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">관심사·콘텐츠</h1>
          <p className="text-xs text-ds-muted">
            관심사 추출 결과와 발행 글 매칭 · 발송일 이전에 발행된 글만 추천
          </p>
          {data.ai && (
            <p
              role="note"
              aria-label="AI 분석 상태"
              className={`mt-1 w-fit rounded-full px-2.5 py-1 text-xs font-medium ${data.ai.enabled || data.ai.saved_answers ? "bg-ds-brand-50 text-ds-brand-600" : "bg-ds-warn-50 text-ds-warn-600"}`}
            >
              {data.ai.enabled
                ? `AI 분석 켜짐 (${data.ai.model}) · AI가 판단한 결과 ${data.ai.ai_records}건`
                : data.ai.saved_answers
                  ? `저장된 AI 결과 사용 중 · AI가 판단한 결과 ${data.ai.ai_records}건 (새 질문은 규칙으로 판단${data.ai.rules_only_waiting ? `, AI 확인이 필요한 결과 ${data.ai.rules_only_waiting}건` : ""})`
                  : `AI 꺼짐 · 규칙만으로 판단합니다${data.ai.rules_only_waiting ? ` (AI 확인이 필요한 결과 ${data.ai.rules_only_waiting}건)` : ""}`}
            </p>
          )}
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            className="relative rounded-lg border border-ds-line px-2.5 py-[7px] text-xs font-medium"
            title="담당자 확인이 필요한 항목 보기"
            onClick={() => setDrawer({ title: "담당자 확인이 필요한 항목", records: records.filter((r) => r.needs_review) })}
          >
            담당자 확인{" "}
            <span className="rounded-full bg-ds-danger-500 px-1.5 py-px text-[11px] text-white">
              {reviewCount}
            </span>
          </button>
          <select
            className={select}
            aria-label="행사 선택"
            value={eventId}
            onChange={(e) => {
              setEventId(e.target.value);
              setTopic(null);
            }}
          >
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
              disabled={!canEdit || running || !eventId}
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

      <div className="grid grid-cols-2 items-start gap-4">
        <div>
          <h2 className="mb-2.5 text-base font-bold text-ds-strong">
            관심사 추출 결과 · 참석자 {event?.attended ?? records.length}명
          </h2>
          <TopicTable
            rows={rows}
            selected={current}
            onSelect={setTopic}
            onReview={(t) =>
              setDrawer({
                title: `담당자 확인이 필요한 항목 · ${t}`,
                records: records.filter((r) => r.primary_topic === t && r.needs_review),
              })
            }
          />
        </div>
        <div>
          <h2 className="mb-2.5 text-base font-bold text-ds-strong">
            콘텐츠 매칭 · {current ?? "관심사를 선택하세요"}
          </h2>
          <ContentMatching rows={articles} />
        </div>
      </div>

      <div className="grid grid-cols-[420px_1fr] items-start gap-4">
        <UnmetCard unmet={data.unmet} topic={current} />
        <AnswerDraftCard
          key={`${eventId}:${groups.length}`}
          groups={groups}
          answers={data.answers}
          eventId={eventId}
          canEdit={canEdit}
          isHead={isHead}
          onEvidence={openQuestion}
          onApplied={changed}
        />
      </div>

      {drawer && (
        <EvidenceDrawer
          title={drawer.title}
          records={drawer.records}
          topics={topicNames}
          canEdit={canEdit}
          onClose={() => setDrawer(null)}
          onChanged={changed}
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

const COLS = "grid-cols-[148px_56px_1fr_158px]";

function TopicTable({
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
  return (
    <div
      role="table"
      aria-label="관심사 추출 결과"
      className="overflow-hidden rounded-xl border border-ds-line bg-ds-surface"
    >
      <div role="row" className={`grid ${COLS} h-10 items-center bg-ds-neutral px-4 text-xs font-medium text-ds-muted`}>
        <span role="columnheader">관심사</span>
        <span role="columnheader">대상</span>
        <span role="columnheader">주요 근거</span>
        <span role="columnheader">판단</span>
      </div>
      {rows.map((r, i) => {
        const sel = r.topic === selected;
        const j = JUDGE[r.judgement];
        const tone: ChipTone = r.topic === UNCLASSIFIED ? "neutral" : TOPIC_TONES[i % TOPIC_TONES.length];
        return (
          <div
            key={r.topic}
            role="row"
            onClick={() => onSelect(r.topic)}
            className={`grid ${COLS} min-h-12 cursor-pointer items-center border-t border-ds-line px-4 text-sm leading-[1.35] ${sel ? "bg-ds-brand-50" : "hover:bg-gray-50"}`}
          >
            <span role="cell" className="py-1.5">
              {sel ? (
                <span className="pl-2.5 text-xs font-medium text-ds-brand-600">{r.topic}</span>
              ) : (
                <Chip tone={tone}>{r.topic}</Chip>
              )}
            </span>
            <span role="cell" className="py-1.5">{r.count}</span>
            <span role="cell" className="py-1.5 text-ds-text">{r.basis}</span>
            <span role="cell" className="flex items-center gap-1.5 py-1.5">
              <Chip tone={j.tone}>{j.label}</Chip>
              {r.reviewCount > 0 && (
                <button
                  type="button"
                  title="담당자 확인이 필요한 항목 보기"
                  onClick={(e) => {
                    e.stopPropagation();
                    onReview(r.topic);
                  }}
                  className="rounded-full bg-ds-warn-50 px-2 py-0.5 text-[11px] font-medium text-ds-warn-600"
                >
                  확인 {r.reviewCount}
                </button>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function ContentMatching({ rows }: { rows: ReturnType<typeof articleRows> }) {
  if (!rows.length)
    return (
      <div className="rounded-xl border border-ds-line bg-ds-surface px-5 py-7 text-center text-[13px] text-ds-muted">
        이 관심사로 발행된 글이 없습니다. 억지로 추천하지 않고 미충족 관심사로 기록합니다.
      </div>
    );
  return (
    <div className="rounded-xl border border-ds-line bg-ds-surface px-5">
      {rows.map(({ article: a, rank, excluded, basis, recommendedCount }) => (
        <div
          key={a.article_id}
          className="flex items-center justify-between gap-3 border-b border-ds-line py-3 last:border-b-0"
        >
          <div className="min-w-0">
            <a
              href={a.url}
              target="_blank"
              rel="noreferrer"
              className="block text-sm leading-5 font-medium text-ds-strong hover:underline"
            >
              {a.title}
            </a>
            <small className="text-xs text-ds-muted">
              {a.channel} · {mmdd(a.published_at)} {excluded ? "예정" : "발행"} ·{" "}
              {excluded ? "발송일 이후" : basis}
              {recommendedCount > 0 ? ` · ${recommendedCount}명에게 추천` : ""}
            </small>
          </div>
          {excluded ? (
            <Chip tone="neutral" title={a.status_reason ?? undefined}>제외</Chip>
          ) : rank ? (
            <Chip tone="brand">추천 {rank}</Chip>
          ) : (
            <Chip tone="neutral">후보</Chip>
          )}
        </div>
      ))}
    </div>
  );
}

function UnmetCard({ unmet, topic }: { unmet: Unmet | null; topic: string | null }) {
  const byTopic = unmet?.["주제별 미충족 질문 수"] ?? [];
  const questions = unmet?.["답하는 글이 없는 질문"] ?? [];
  const noArticle = unmet?.["발행 글이 없는 주제"] ?? [];
  // 선택한 관심사에 미충족 질문이 있으면 그 관심사를, 없으면 가장 많은 관심사를 보여 줍니다.
  const focus = byTopic.find(([t]) => t === topic) ?? byTopic[0];
  const list = focus ? questions.filter((q) => q.topic === focus[0]).slice(0, 3) : [];
  return (
    <section aria-label="미충족 관심사" className="rounded-xl border border-ds-line bg-ds-surface p-5">
      <div className="mb-3.5 flex items-center justify-between">
        <h3 className="text-base font-bold text-ds-strong">미충족 관심사</h3>
        {(focus || noArticle.length > 0) && <Chip tone="warn">기획 필요</Chip>}
      </div>
      {focus ? (
        <>
          <h4 className="mb-2 text-sm font-medium text-ds-strong">
            {focus[0]} 관심 {focus[1]}명 · 질문에 답하는 글 없음
          </h4>
          <p className="text-xs leading-[18px] text-ds-muted">
            관련 글이 없으면 억지로 추천하지 않고 미충족 관심사로 기록합니다. 콘텐츠 기획 인사이트로 대시보드에 반영됩니다.
          </p>
          {list.length > 0 && (
            <ul className="mt-2.5 border-t border-ds-line">
              {list.map((q) => (
                <li
                  key={q.question}
                  className="flex justify-between gap-3 border-b border-ds-line py-[7px] text-xs text-ds-text"
                >
                  <span>{q.question}</span>
                  <span className="whitespace-nowrap text-ds-muted">{q.participants}명</span>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p className="text-xs text-ds-muted">지금은 답하는 글이 없는 질문이 없습니다.</p>
      )}
      {noArticle.length > 0 && (
        <p className="mt-2.5 text-xs text-ds-muted">발행 글이 없는 주제: {noArticle.join(", ")}</p>
      )}
    </section>
  );
}
