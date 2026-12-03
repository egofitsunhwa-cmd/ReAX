"use client";

// Figma 노드 12:594(Tabs), 12:607(업로드·결과), 12:708(Footer)
import { useRouter } from "next/navigation";
import { useRef, useState, useTransition } from "react";

import { Badge, button, Caret } from "@/components/ds";
import type { ImportIssue, ImportKind, ImportPreview } from "@/lib/imports";

import { confirmImport, validateImport } from "./actions";

const EMPTY = "—";
const MAX_FILE_BYTES = 10 * 1024 * 1024;

const TABS: { label: string; kind: ImportKind }[] = [
  { label: "참가자 명단", kind: "roster" },
  { label: "만족도 설문", kind: "survey" },
  { label: "연락 기록", kind: "contacts" },
];

const ISSUE_BADGES = {
  invalid: { label: "형식 오류", tone: "danger" },
  unknown_value: { label: "확인 필요", tone: "warn" },
  duplicate: { label: "중복", tone: "warn" },
} as const;

type EventOption = { event_id: string; name: string };

export function DataImport({ events }: { events: EventOption[] }) {
  const router = useRouter();
  const [kind, setKind] = useState<ImportKind>("roster");
  const [eventId, setEventId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [notice, setNotice] = useState<{ error: boolean; text: string }>();
  const [confirmed, setConfirmed] = useState(false);
  const [pending, startTransition] = useTransition();
  const input = useRef<HTMLInputElement>(null);

  const selected = events.find((event) => event.event_id === eventId);
  const ready = file !== null && (kind !== "roster" || eventId !== "");

  /** 입력이 바뀌면 이전 검증 결과는 더 이상 맞지 않습니다. */
  function reset() {
    setPreview(null);
    setNotice(undefined);
    setConfirmed(false);
  }

  function chooseFile(next: File | undefined) {
    if (!next || pending) return;
    reset();
    if (!next.name.toLowerCase().endsWith(".xlsx")) {
      setFile(null);
      setNotice({ error: true, text: ".xlsx 파일을 선택해 주세요." });
    } else if (next.size > MAX_FILE_BYTES) {
      setFile(null);
      setNotice({ error: true, text: "10MB 이하의 파일을 선택해 주세요." });
    } else {
      setFile(next);
    }
  }

  function formData() {
    const form = new FormData();
    form.set("kind", kind);
    form.set("eventId", eventId);
    form.set("file", file!);
    return form;
  }

  function run(action: () => Promise<void>) {
    setNotice(undefined);
    startTransition(async () => {
      try {
        await action();
      } catch {
        setNotice({
          error: true,
          text: "요청에 실패했습니다. 파일을 다시 선택해 주세요.",
        });
      }
    });
  }

  function validate() {
    run(async () => {
      const result = await validateImport(formData());
      setConfirmed(false);
      if (result.ok) setPreview(result.preview);
      else {
        setPreview(null);
        setNotice({ error: true, text: result.message });
      }
    });
  }

  function confirm() {
    run(async () => {
      const result = await confirmImport(formData());
      setNotice({
        error: !result.ok,
        text: result.ok ? result.summary : result.message,
      });
      if (result.ok) {
        setConfirmed(true);
        router.refresh();
      }
    });
  }

  return (
    <>
      <div className="flex items-center justify-between border-b border-ds-line">
        <div role="tablist" className="flex gap-1">
          {TABS.map((tab) => {
            const active = tab.kind === kind;
            return (
              <button
                key={tab.label}
                type="button"
                role="tab"
                aria-selected={active}
                disabled={pending}
                onClick={() => {
                  if (active) return;
                  setKind(tab.kind);
                  setFile(null);
                  reset();
                }}
                className={`flex flex-col items-center gap-2.5 px-3 pt-2 text-sm ${
                  active ? "font-medium text-ds-strong" : "text-ds-muted"
                }`}
              >
                {tab.label}
                <span
                  className={`h-0.5 w-10 ${active ? "bg-ds-brand-500" : "bg-ds-surface"}`}
                />
              </button>
            );
          })}
        </div>
        {kind !== "contacts" && <button
          type="button"
          className={button.text}
          disabled={!preview?.standardized_xlsx || pending}
          onClick={() => {
            if (!preview?.standardized_xlsx) return;
            const bytes = Uint8Array.from(atob(preview.standardized_xlsx), (character) => character.charCodeAt(0));
            const workbook = new Blob([bytes], {
              type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            });
            download(workbook, kind === "roster" ? "표준화_참가자_명단.xlsx" : "표준화_만족도_설문.xlsx");
          }}
        >
          표준 양식 다운로드
        </button>}
      </div>

      <div className="flex items-start gap-4">
        <section className="flex w-[420px] shrink-0 flex-col gap-3.5 rounded-xl border border-ds-line bg-ds-surface p-5">
          <h2 className="text-base font-bold text-ds-strong">파일 업로드</h2>

          <button
            type="button"
            disabled={pending}
            onClick={() => input.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              chooseFile(e.dataTransfer.files[0]);
            }}
            className="flex flex-col items-center gap-1.5 rounded-[10px] border border-dashed border-ds-line bg-ds-neutral p-6"
          >
            <span className="max-w-full truncate text-sm font-medium text-ds-strong">
              {file?.name ?? EMPTY}
            </span>
            <span className="text-xs text-ds-muted">
              {describeFile(file, preview)}
            </span>
          </button>
          <input
            ref={input}
            type="file"
            accept=".xlsx"
            aria-label="업로드할 엑셀 파일"
            className="hidden"
            onChange={(e) => {
              chooseFile(e.target.files?.[0]);
              e.target.value = ""; // 같은 파일을 다시 골라도 반영합니다.
            }}
          />

          <div className="flex flex-col gap-1">
            <span className="text-xs font-medium">행사</span>
            <label className="relative flex h-10 items-center rounded-lg border border-ds-line px-3 text-sm focus-within:ring-2 focus-within:ring-ds-brand-500">
              <span className="truncate">
                {kind !== "roster" ? (
                  "파일의 행사 ID 사용"
                ) : (
                  <>
                    {selected
                      ? `${selected.event_id} ${selected.name}`
                      : "행사를 선택해 주세요"}{" "}
                    <Caret />
                  </>
                )}
              </span>
              <select
                value={eventId}
                disabled={kind !== "roster" || pending}
                onChange={(e) => {
                  setEventId(e.target.value);
                  reset();
                }}
                aria-label="행사"
                className="absolute inset-0 cursor-pointer opacity-0 disabled:cursor-default"
              >
                <option value="">행사를 선택해 주세요</option>
                {events.map((event) => (
                  <option key={event.event_id} value={event.event_id}>
                    {event.event_id} {event.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              className={button.secondary}
              disabled={pending}
              onClick={() => input.current?.click()}
            >
              파일 변경
            </button>
            <button
              type="button"
              className={button.primary}
              disabled={!ready || pending}
              onClick={validate}
            >
              검증 실행
            </button>
          </div>
        </section>

        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <div className="flex gap-3" aria-live="polite">
            <Kpi label="성공" value={preview?.succeeded} />
            <Kpi
              label="실패"
              value={preview?.failed}
              note="형식 오류"
              tone="text-ds-danger-500"
            />
            <Kpi
              label="중복"
              value={preview?.duplicates}
              note="재등록 방지"
              tone="text-ds-warn-600"
            />
            <Kpi
              label="확인 필요"
              value={preview?.needs_review}
              note="알 수 없는 값"
              tone="text-ds-warn-600"
            />
          </div>
          {kind === "contacts" && preview?.link_review_count != null && (
            <p className="text-sm text-ds-muted">등록 후 참가자 연결 확인 필요 {preview.link_review_count}건</p>
          )}
          <PreviewTable preview={preview} />
        </div>
      </div>

      <div className="flex items-center justify-end gap-2">
        {/* 처리 상태 안내(디자인에는 없는 문구) */}
        <p
          role="status"
          className={`mr-auto text-sm ${notice?.error ? "text-ds-danger-500" : "text-ds-brand-600"}`}
        >
          {pending ? "처리 중…" : notice?.text}
        </p>
        <button
          type="button"
          className={button.secondary}
          disabled={!preview?.issues.length}
          onClick={() => downloadIssues(preview!.issues)}
        >
          오류 행 다운로드
        </button>
        <button
          type="button"
          className={button.primary}
          disabled={!preview?.succeeded || confirmed || pending}
          onClick={confirm}
        >
          등록 확정 ({preview?.succeeded ?? EMPTY}
          {preview ? "건" : ""})
        </button>
      </div>
    </>
  );
}

function describeFile(file: File | null, preview: ImportPreview | null) {
  if (!file) return "파일을 선택해 주세요";
  if (!preview) return "검증 전";
  const template = preview.template
    ? ` · 양식 ${preview.template} 자동 인식`
    : "";
  const columns = preview.matched_columns;
  return `${preview.total}행${template} · 항목 이름 매칭 ${columns}/${columns}`;
}

function Kpi({
  label,
  value,
  note,
  tone,
}: {
  label: string;
  value?: number;
  note?: string;
  tone?: string;
}) {
  return (
    <dl className="flex min-w-0 flex-1 flex-col gap-1.5 rounded-xl border border-ds-line bg-ds-surface px-5 py-4 whitespace-nowrap">
      <dt className="text-xs text-ds-muted">{label}</dt>
      <dd className="flex items-end gap-2">
        <span className="text-2xl font-bold text-ds-strong">
          {value === undefined ? EMPTY : `${value}건`}
        </span>
        {note && <span className={`text-xs font-medium ${tone}`}>{note}</span>}
      </dd>
    </dl>
  );
}

const previewColumns = [
  "w-[110px] shrink-0",
  "min-w-0 flex-1",
  "min-w-0 flex-1",
  "w-[130px] shrink-0",
];

function PreviewTable({ preview }: { preview: ImportPreview | null }) {
  const rows = preview
    ? [
        ...preview.standardizations.map((item) => ({
          key: `${item.rule}:${item.standard}`,
          cells: [item.field, item.original, item.standard],
          badge: <Badge tone="brand">{item.rule}</Badge>,
          title: undefined,
        })),
        ...preview.issues.map((issue) => {
          const { label, tone } = ISSUE_BADGES[issue.kind];
          return {
            key: `${issue.row}:${issue.kind}`,
            cells: [issue.field || EMPTY, issue.value || "(빈 값)", EMPTY],
            badge: <Badge tone={tone}>{label}</Badge>,
            title: issue.message,
          };
        }),
        ...preview.contact_checks.map(({ row, event_id }) => ({
          key: `contact:${row}`,
          cells: ["Q8 이메일", `(빈 값) · ${event_id} ${row}행`, EMPTY],
          badge: <Badge tone="warn">연락처 확인 필요</Badge>,
          title: "연락을 원하지만 이메일이 없습니다. 응답은 저장됩니다.",
        })),
      ]
    : [];

  return (
    <div
      role="table"
      aria-label="표준화 미리보기"
      className="overflow-hidden rounded-xl border border-ds-line bg-ds-surface"
    >
      <div
        role="row"
        className="flex h-10 items-center gap-3 border-b border-ds-line bg-ds-neutral px-4"
      >
        {["원본 항목", "원본 값", "표준 값", "규칙"].map((heading, index) => (
          <div
            key={heading}
            role="columnheader"
            className={`text-xs font-medium text-ds-muted ${previewColumns[index]}`}
          >
            {heading}
          </div>
        ))}
      </div>
      {rows.length === 0 && (
        <p className="flex h-11 items-center px-4 text-sm text-ds-muted">
          {EMPTY}
        </p>
      )}
      {rows.map((row) => (
        <div
          key={row.key}
          role="row"
          title={row.title}
          className="flex min-h-11 items-center gap-3 border-b border-ds-line px-4 text-sm"
        >
          {row.cells.map((cell, index) => (
            <div
              key={index}
              role="cell"
              className={`break-all ${previewColumns[index]}`}
            >
              {cell}
            </div>
          ))}
          <div role="cell" className={previewColumns[3]}>
            {row.badge}
          </div>
        </div>
      ))}
    </div>
  );
}

function downloadIssues(issues: ImportIssue[]) {
  // 엑셀이 수식으로 해석할 수 있는 값은 문자열로 고정합니다.
  const escape = (value: string | number) => {
    const text = String(value).replace(/^([=+\-@\t\r])/, "'$1");
    return `"${text.replaceAll('"', '""')}"`;
  };
  const lines = [
    ["행 번호", "원본 항목", "원본 값", "구분", "사유"],
    ...issues.map((issue) => [
      issue.row,
      issue.field,
      issue.value,
      ISSUE_BADGES[issue.kind].label,
      issue.message,
    ]),
  ].map((line) => line.map(escape).join(","));

  // BOM이 있어야 엑셀에서 한글이 깨지지 않습니다.
  const blob = new Blob(["﻿" + lines.join("\r\n")], {
    type: "text/csv;charset=utf-8",
  });
  download(blob, "오류_행.csv");
}

function download(blob: Blob, filename: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}
