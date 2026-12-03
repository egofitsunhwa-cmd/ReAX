"use client";

// Figma 노드 12:794(PageHeader), 12:803(Tabs), 12:819(Toolbar), 12:830(Table)
import Link from "next/link";
import { useRef, useState } from "react";

import { Badge, button, Caret } from "@/components/ds";
import { Pagination, pageWindow } from "@/components/pagination";
import {
  type Filters,
  INITIAL_FILTERS,
  type MergeProfile,
  PAGE_SIZE,
  type ParticipantPage,
  type Tab,
} from "@/lib/participants";

import { fetchParticipants, previewMerge } from "./actions";
import { MergeDialog } from "./merge-dialog";

const EMPTY = "—";

const TABS: { id: Tab; label: string }[] = [
  { id: "all", label: "전체" },
  { id: "duplicate", label: "동일인 확인 필요" },
  { id: "contact", label: "연락처 확인 필요" },
  { id: "unlinked", label: "미식별 설문" },
  { id: "conflict", label: "동의 충돌" },
];

const CONSENT_OPTIONS = [
  ["opted_in", "동의"],
  ["opted_out", "미동의"],
  ["unknown", "확인 필요"],
] as const;

const ATTENDANCE_OPTIONS = [
  ["attended", "참석"],
  ["absent", "불참"],
  ["unknown", "미확정"],
] as const;

const VISIT_OPTIONS = [
  ["1", "1회 참석"],
  ["2+", "2회 이상(재참석)"],
  ["0", "참석 이력 없음"],
] as const;

const CONTACT_OPTIONS = [
  ["yes", "연락 이력 있음"],
  ["no", "연락 이력 없음"],
] as const;

const headings = [
  "참가자",
  "소속 · 직함",
  "참여 이력",
  "관심사",
  "수신 동의",
  "최근 연락",
];
const columns = [
  "min-w-0 flex-1",
  "w-[170px] shrink-0",
  "w-[150px] shrink-0",
  "w-[170px] shrink-0",
  "w-[110px] shrink-0",
  "w-[120px] shrink-0",
];
const checkbox =
  "size-4 shrink-0 appearance-none rounded border border-ds-line bg-ds-surface checked:border-ds-brand-500 checked:bg-ds-brand-500 disabled:cursor-default";

export function Participants({
  events,
  initial,
}: {
  events: { event_id: string; name: string }[];
  initial: ParticipantPage;
}) {
  const [filters, setFilters] = useState<Filters>(INITIAL_FILTERS);
  const [data, setData] = useState(initial);
  const [checked, setChecked] = useState<string[]>([]);
  const [pair, setPair] = useState<[MergeProfile, MergeProfile] | null>(null);
  const [notice, setNotice] = useState<{ error: boolean; text: string }>();
  const latest = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const isSurvey = filters.tab === "contact" || filters.tab === "unlinked";
  const pageCount = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
  const start = (data.page - 1) * PAGE_SIZE;
  const allChecked =
    data.rows.length > 0 && data.rows.every((row) => checked.includes(row.id));

  /** 가장 마지막 요청의 결과만 화면에 반영합니다. */
  async function load(next: Filters) {
    const request = ++latest.current;
    try {
      const result = await fetchParticipants(next);
      if (request === latest.current) setData(result);
    } catch {
      if (request === latest.current) {
        setNotice({ error: true, text: "목록을 불러오지 못했습니다." });
      }
    }
  }

  function update(change: Partial<Filters>, delay = 0) {
    const next = { ...filters, page: 1, ...change };
    setFilters(next);
    setNotice(undefined);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => load(next), delay);
  }

  function toggle(ids: string[], on: boolean) {
    setChecked((current) => {
      const others = current.filter((id) => !ids.includes(id));
      return on ? [...others, ...ids] : others;
    });
  }

  async function openMerge() {
    setNotice(undefined);
    try {
      const result = await previewMerge(checked);
      if (result.ok) setPair(result.profiles);
      else setNotice({ error: true, text: result.message });
    } catch {
      setNotice({ error: true, text: "동일인 후보를 불러오지 못했습니다." });
    }
  }

  function merged() {
    setPair(null);
    setChecked([]);
    setNotice({ error: false, text: "병합했습니다." });
    load(filters);
  }

  return (
    <>
      <div className="flex items-end gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">참가자</h1>
          <p className="text-xs text-ds-muted">
            이메일 기준으로 동일인을 묶어 참가자별 통합 프로필을 만듭니다
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" className={button.secondary}>
            내보내기
          </button>
          <button type="button" className={button.primary} onClick={openMerge}>
            수동 병합
          </button>
        </div>
      </div>

      <div role="tablist" className="flex gap-1 border-b border-ds-line">
        {TABS.map(({ id, label }) => {
          const active = filters.tab === id;
          const count = data.counts[id];
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={active}
              disabled={count === null}
              onClick={() => {
                setChecked([]);
                update({ tab: id, consent: "", attendance: "", topic: "", visits: "", contacted: "" });
              }}
              className={`flex flex-col items-center gap-2.5 px-3 pt-2 text-sm ${
                active ? "font-medium text-ds-strong" : "text-ds-muted"
              }`}
            >
              {label} {count === null ? EMPTY : count.toLocaleString("ko-KR")}
              <span
                className={`h-0.5 w-10 ${active ? "bg-ds-brand-500" : "bg-ds-surface"}`}
              />
            </button>
          );
        })}
      </div>

      <div className="flex items-center gap-2">
        <input
          type="search"
          value={filters.query}
          onChange={(e) => update({ query: e.target.value }, 250)}
          placeholder="이름, 회사, 직함, 이메일 검색"
          aria-label="참가자 검색"
          className="h-9 w-80 rounded-full border border-ds-line bg-ds-surface px-3.5 text-[13px] shadow-sm placeholder:text-ds-muted focus:border-ds-brand-500 focus:outline-none"
        />
        <Filter
          label="행사"
          placeholder="행사 전체"
          value={filters.eventId}
          options={events.map((e) => [e.event_id, `${e.event_id} ${e.name}`])}
          shown={filters.eventId}
          onChange={(eventId) => update({ eventId })}
        />
        <Filter
          label="관심사"
          placeholder="관심사 전체"
          value={filters.topic}
          options={data.topics.map((t) => [t, t])}
          disabled={isSurvey || data.topics.length === 0}
          onChange={(topic) => update({ topic })}
        />
        <Filter
          label="참석 횟수"
          placeholder="참석 횟수"
          value={filters.visits}
          options={VISIT_OPTIONS}
          disabled={isSurvey}
          onChange={(visits) => update({ visits: visits as Filters["visits"] })}
        />
        <Filter
          label="연락 상태"
          placeholder="연락 상태"
          value={filters.contacted}
          options={CONTACT_OPTIONS}
          disabled={isSurvey}
          onChange={(contacted) =>
            update({ contacted: contacted as Filters["contacted"] })
          }
        />
        <Filter
          label="수신 동의"
          placeholder="수신 동의"
          value={filters.consent}
          options={CONSENT_OPTIONS}
          disabled={isSurvey}
          onChange={(consent) =>
            update({ consent: consent as Filters["consent"] })
          }
        />
        <Filter
          label="참석 여부"
          placeholder="참석 여부"
          value={filters.attendance}
          options={ATTENDANCE_OPTIONS}
          disabled={isSurvey}
          onChange={(attendance) =>
            update({ attendance: attendance as Filters["attendance"] })
          }
        />
      </div>

      <div
        role="table"
        aria-label="참가자 목록"
        className="overflow-hidden rounded-xl border border-ds-line bg-ds-surface"
      >
        <div
          role="row"
          className="flex h-10 items-center gap-3 border-b border-ds-line bg-ds-neutral px-4"
        >
          <input
            type="checkbox"
            aria-label="이 페이지 모두 선택"
            className={checkbox}
            checked={allChecked}
            disabled={isSurvey || data.rows.length === 0}
            onChange={(e) =>
              toggle(
                data.rows.map((row) => row.id),
                e.target.checked,
              )
            }
          />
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

        {data.rows.length === 0 && (
          <p className="flex h-[60px] items-center border-b border-ds-line px-4 text-sm text-ds-muted">
            해당하는 항목이 없습니다.
          </p>
        )}
        {data.rows.map((row) => (
          <div
            key={row.id}
            role="row"
            className={`relative flex h-[60px] items-center gap-3 border-b border-ds-line px-4 text-sm ${
              checked.includes(row.id) ? "bg-ds-brand-50" : ""
            } ${isSurvey ? "" : "hover:bg-ds-brand-50"}`}
          >
            <input
              type="checkbox"
              aria-label={`${row.name} 선택`}
              // 행 전체 링크보다 위에 두어 따로 선택할 수 있게 합니다.
              className={`relative z-10 ${checkbox}`}
              checked={checked.includes(row.id)}
              disabled={isSurvey}
              onChange={(e) => toggle([row.id], e.target.checked)}
            />
            <div role="cell" className={`flex flex-col gap-0.5 ${columns[0]}`}>
              {isSurvey ? (
                <span className="truncate font-medium text-ds-strong">
                  {row.name}
                </span>
              ) : (
                // after 영역이 행 전체를 덮어 어디를 눌러도 상세로 이동합니다.
                <Link
                  href={`/participants/${row.id}`}
                  className="font-medium text-ds-strong after:absolute after:inset-0"
                >
                  {row.name}
                </Link>
              )}
              <span className="truncate text-xs text-ds-muted">
                {row.email}
              </span>
            </div>
            <div role="cell" className={`truncate ${columns[1]}`}>
              {row.affiliation}
            </div>
            <div role="cell" className={`flex gap-1.5 ${columns[2]}`}>
              {row.history.length === 0 ? (
                <span className="text-ds-muted">{EMPTY}</span>
              ) : (
                row.history.map((tag) => (
                  <Badge key={tag.label} tone={tag.tone}>
                    {tag.label}
                  </Badge>
                ))
              )}
            </div>
            <div role="cell" className={`truncate text-ds-text ${columns[3]}`} title={row.topic ?? undefined}>
              {row.topic ?? <span className="text-ds-muted">{EMPTY}</span>}
            </div>
            <div role="cell" className={`flex ${columns[4]}`}>
              <Badge tone={row.consent?.tone}>
                {row.consent?.label ?? EMPTY}
              </Badge>
            </div>
            <div role="cell" className={`truncate ${columns[5]}`}>
              {row.lastContact}
            </div>
          </div>
        ))}

        <Pagination
          summary={
            data.total === 0
              ? `0${isSurvey ? "건" : "명"}`
              : `${data.total.toLocaleString("ko-KR")}${isSurvey ? "건" : "명"} 중 ${start + 1}–${start + data.rows.length}`
          }
          page={data.page}
          pages={pageWindow(data.page, pageCount)}
          pageCount={pageCount}
          onChange={(page) => update({ page })}
        />
      </div>

      {/* 처리 결과 안내(디자인에는 없는 문구) */}
      <p
        role="status"
        className={`text-sm ${notice?.error ? "text-ds-danger-500" : "text-ds-brand-600"}`}
      >
        {notice?.text}
      </p>

      {pair && (
        <MergeDialog
          profiles={pair}
          onClose={() => setPair(null)}
          onMerged={merged}
        />
      )}
    </>
  );
}

/** 버튼 모양은 디자인대로 두고, 투명한 select를 겹쳐 선택하게 합니다. */
function Filter({
  label,
  placeholder,
  value,
  shown,
  options,
  disabled,
  onChange,
}: {
  label: string;
  placeholder: string;
  value: string;
  /** 선택했을 때 버튼에 보일 문구(없으면 선택지 이름) */
  shown?: string;
  options: readonly (readonly [string, string])[] | string[][];
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  const selected = options.find(([key]) => key === value)?.[1];
  return (
    <label
      className={`relative focus-within:ring-2 focus-within:ring-ds-brand-500 ${button.secondary} ${disabled ? "opacity-50" : ""}`}
    >
      {(value && (shown || selected)) || placeholder} <Caret />
      <select
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        aria-label={label}
        className="absolute inset-0 cursor-pointer opacity-0 disabled:cursor-default"
      >
        <option value="">{label} 전체</option>
        {options.map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}
