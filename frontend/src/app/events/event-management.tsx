"use client";

// Figma 노드 12:322(Toolbar), 12:331(EventTable), 12:466(하단 카드)
import { useState } from "react";

import { Badge, button, Caret } from "@/components/ds";
import { Pagination } from "@/components/pagination";
import type { EventDetail } from "@/lib/api";

const followUpTones = {
  예정: "info",
  완료: "neutral",
  "초안 미생성": "warn",
  "발송 완료": "brand",
} as const;

export type FollowUpStage = keyof typeof followUpTones;

const PAGE_SIZE = 10;
const EMPTY = "—";
const row =
  "flex items-center gap-3 border-b border-ds-line px-4 text-left whitespace-nowrap";
// 열 너비: 행사 ID, 행사명, 개최일, 유형, 참가자, 후속 단계, 자료
const columns = [
  "w-24",
  "min-w-0 flex-1",
  "w-[100px]",
  "w-[90px]",
  "w-[70px]",
  "w-[150px]",
  "w-[120px]",
];
const headings = [
  "행사 ID",
  "행사명",
  "개최일",
  "유형",
  "참가자",
  "후속 단계",
  "자료",
];

function eventQuarter(date: string) {
  const [year, month] = date.split("-");
  return `${year}년 ${Math.ceil(Number(month) / 3)}분기`;
}

function EventFilter({
  label,
  allLabel,
  value,
  options,
  onChange,
}: {
  label: string;
  allLabel: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  return (
    <label className={`relative focus-within:ring-2 focus-within:ring-ds-brand-500 ${button.secondary}`}>
      {value || allLabel} <Caret />
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-label={label}
        className="absolute inset-0 cursor-pointer opacity-0"
      >
        <option value="">{allLabel}</option>
        {options.map((option) => <option key={option}>{option}</option>)}
      </select>
    </label>
  );
}

export function EventManagement({
  events,
  followUpStages,
}: {
  events: EventDetail[];
  followUpStages: Record<string, FollowUpStage>;
}) {
  const [query, setQuery] = useState("");
  const [type, setType] = useState("");
  const [stageFilter, setStageFilter] = useState("");
  const [quarter, setQuarter] = useState("");
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState(events[0]?.event_id);

  const types = [...new Set(events.map((event) => event.event_type))];
  const quarters = [...new Set(events.map((event) => eventQuarter(event.event_date)))].sort();
  const keyword = query.trim().toLowerCase();
  const matches = events.filter(
    (event) =>
      (type === "" || event.event_type === type) &&
      (stageFilter === "" || followUpStages[event.event_id] === stageFilter) &&
      (quarter === "" || eventQuarter(event.event_date) === quarter) &&
      `${event.event_id} ${event.name}`.toLowerCase().includes(keyword),
  );
  const pageCount = Math.max(1, Math.ceil(matches.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const start = (currentPage - 1) * PAGE_SIZE;
  const visible = matches.slice(start, start + PAGE_SIZE);
  const selected = events.find((event) => event.event_id === selectedId);

  return (
    <>
      <div className="flex items-center gap-2">
        <input
          type="search"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setPage(1);
          }}
          placeholder="행사명, 행사 ID 검색"
          aria-label="행사 검색"
          className="h-9 w-80 rounded-full border border-ds-line bg-white px-3.5 text-[13px] placeholder:text-ds-muted"
        />
        <EventFilter
          label="행사 유형"
          allLabel="유형 전체"
          value={type}
          options={types}
          onChange={(value) => {
            setType(value);
            setPage(1);
          }}
        />
        <EventFilter
          label="후속 단계"
          allLabel="상태 전체"
          value={stageFilter}
          options={Object.keys(followUpTones)}
          onChange={(value) => {
            setStageFilter(value);
            setPage(1);
          }}
        />
        <EventFilter
          label="개최일 분기"
          allLabel="분기 전체"
          value={quarter}
          options={quarters}
          onChange={(value) => {
            setQuarter(value);
            setPage(1);
          }}
        />
      </div>

      <div
        role="table"
        aria-label="행사 목록"
        className="overflow-hidden rounded-xl border border-ds-line bg-ds-surface"
      >
        <div role="row" className={`h-10 bg-ds-neutral ${row}`}>
          {headings.map((heading, index) => (
            <div
              key={heading}
              role="columnheader"
              className={`text-xs font-medium text-ds-muted ${columns[index]}`}
            >
              {heading}
            </div>
          ))}
        </div>

        {visible.map((event) => {
          const isSelected = event.event_id === selectedId;
          const stage = followUpStages[event.event_id];
          const cells = [
            event.event_id,
            <button
              key="name"
              type="button"
              // 행 전체를 눌러 선택할 수 있게 넓힙니다.
              className="block w-full truncate text-left after:absolute after:inset-0"
              aria-pressed={isSelected}
              onClick={() => setSelectedId(event.event_id)}
            >
              {event.name}
            </button>,
            event.event_date.replaceAll("-", "."),
            event.event_type,
            event.applications === 0 ? (event.reported_attendance_count ?? EMPTY) : event.attended,
            <Badge key="stage" tone={followUpTones[stage]}>{stage}</Badge>,
            <Materials key="materials" event={event} />,
          ];
          return (
            <div
              key={event.event_id}
              role="row"
              className={`relative h-[52px] text-sm ${row} ${
                isSelected ? "bg-ds-brand-50" : ""
              }`}
            >
              {cells.map((cell, index) => (
                <div
                  key={headings[index]}
                  role="cell"
                  className={columns[index]}
                >
                  {cell}
                </div>
              ))}
            </div>
          );
        })}

        <Pagination
          summary={
            matches.length === 0
              ? "0건"
              : `${matches.length}건 중 ${start + 1}–${start + visible.length}`
          }
          page={currentPage}
          pages={Array.from({ length: pageCount }, (_, index) => index + 1)}
          pageCount={pageCount}
          onChange={setPage}
        />
      </div>

      <Card title={`선택 행사 자료 · ${selected?.event_id ?? EMPTY}`}>
        <Field label="발표 자료" value={selected?.materials_url} />
        <Field label="만족도 설문" value={selected?.survey_url} />
        <Field label="행사 유형" value={selected?.event_type} />
        <Field label="진행 방식" value={selected?.event_format} />
      </Card>
    </>
  );
}

function Materials({ event }: { event: EventDetail }) {
  if (!event.materials_url && !event.survey_url) {
    return <span className="text-ds-muted">{EMPTY}</span>;
  }
  return (
    <div className="flex items-center gap-1.5">
      {event.materials_url && <Badge>발표</Badge>}
      {event.survey_url && <Badge>설문</Badge>}
    </div>
  );
}

function Card({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="flex min-w-0 flex-1 flex-col gap-3.5 rounded-xl border border-ds-line bg-ds-surface p-5">
      <h2 className="text-base font-bold text-ds-strong">{title}</h2>
      {children}
    </section>
  );
}

function Field({ label, value }: { label: string; value?: string | null }) {
  return (
    <dl className="flex items-center gap-3">
      <dt className="w-[100px] shrink-0 text-xs text-ds-muted">{label}</dt>
      <dd className="min-w-0 flex-1 text-sm break-all">{value || EMPTY}</dd>
    </dl>
  );
}
