"use client";

// Figma 노드 12:322(Toolbar), 12:331(EventTable), 12:466(하단 카드)
import { useState } from "react";

import type { EventDetail } from "@/lib/api";

const PAGE_SIZE = 6;
const EMPTY = "—";
const WORKFLOW_STEPS = [
  "1. 등록",
  "2. 명단·설문",
  "3. 표준화",
  "4. 관심사 추출",
  "5. 초안",
  "6. 승인",
  "7. 가상 발송",
  "8. 영업 인계",
];

const toolbarButton =
  "rounded-[10px] border border-ds-line bg-ds-surface px-4 py-2 text-sm font-medium";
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

export function EventManagement({ events }: { events: EventDetail[] }) {
  const [query, setQuery] = useState("");
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState(events[0]?.event_id);

  const types = [...new Set(events.map((event) => event.event_type))];
  const keyword = query.trim().toLowerCase();
  const matches = events.filter(
    (event) =>
      (type === "" || event.event_type === type) &&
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
          className="h-9 w-80 rounded-full bg-ds-neutral px-3.5 text-[13px] placeholder:text-ds-muted"
        />
        {/* 버튼 모양은 디자인대로 두고, 투명한 select를 겹쳐 선택하게 합니다. */}
        <label
          className={`relative focus-within:ring-2 focus-within:ring-ds-brand-500 ${toolbarButton}`}
        >
          {type || "유형 전체"} <Caret />
          <select
            value={type}
            onChange={(e) => {
              setType(e.target.value);
              setPage(1);
            }}
            aria-label="행사 유형"
            className="absolute inset-0 cursor-pointer opacity-0"
          >
            <option value="">유형 전체</option>
            {types.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        <button type="button" className={toolbarButton}>
          상태 전체 <Caret />
        </button>
        <button type="button" className={toolbarButton}>
          2026 하반기 <Caret />
        </button>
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
            event.applications === 0 ? EMPTY : event.attended,
            <span key="stage" className="text-ds-muted">
              {EMPTY}
            </span>,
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

        <div className="flex h-12 items-center gap-2 px-4">
          <p className="flex-1 text-xs text-ds-muted">
            {matches.length === 0
              ? "0건"
              : `${matches.length}건 중 ${start + 1}–${start + visible.length}`}
          </p>
          <PageButton
            label="‹"
            name="이전 페이지"
            disabled={currentPage === 1}
            onClick={() => setPage(currentPage - 1)}
          />
          {Array.from({ length: pageCount }, (_, index) => index + 1).map(
            (number) => (
              <PageButton
                key={number}
                label={String(number)}
                name={`${number}페이지`}
                active={number === currentPage}
                onClick={() => setPage(number)}
              />
            ),
          )}
          <PageButton
            label="›"
            name="다음 페이지"
            disabled={currentPage === pageCount}
            onClick={() => setPage(currentPage + 1)}
          />
        </div>
      </div>

      <div className="flex items-start gap-4">
        <Card title={`선택 행사 자료 · ${selected?.event_id ?? EMPTY}`}>
          <Field label="발표 자료" value={selected?.materials_url} />
          <Field label="만족도 설문" value={selected?.survey_url} />
          <Field
            label="행사 유형"
            value={selected && `${selected.event_type} · ${EMPTY}`}
          />
        </Card>
        <Card title="신규 행사 워크플로 (동일 과정 자동 적용)">
          <ol className="flex flex-wrap items-center gap-x-1.5 gap-y-2">
            {WORKFLOW_STEPS.map((step, index) => (
              <li key={step} className="flex items-center gap-1.5">
                <Badge>{step}</Badge>
                {index < WORKFLOW_STEPS.length - 1 && (
                  <span aria-hidden className="text-xs text-ds-muted">
                    →
                  </span>
                )}
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </>
  );
}

// 대체 글꼴의 넓은 글리프에도 Figma와 같은 폭을 유지합니다.
function Caret() {
  return (
    <span aria-hidden className="inline-flex w-1 justify-center">
      ▾
    </span>
  );
}

function Badge({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-full bg-ds-neutral px-2.5 py-1 text-xs font-medium text-ds-muted">
      {children}
    </span>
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

function PageButton({
  label,
  name,
  active,
  disabled,
  onClick,
}: {
  label: string;
  name: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={name}
      aria-current={active ? "page" : undefined}
      disabled={disabled}
      onClick={onClick}
      className={`flex size-7 items-center justify-center rounded-md border text-xs font-medium ${
        active
          ? "border-ds-brand-500 bg-ds-brand-50 text-ds-brand-600"
          : "border-ds-line bg-ds-surface"
      }`}
    >
      {label}
    </button>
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
