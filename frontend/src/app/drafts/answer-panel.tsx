"use client";

import { useState } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";
import { approvedAnswerFor, draftAnswerText, normalizeText, questionGroups, type QuestionGroup } from "@/lib/b/aggregate";
import type { Answer, InterestRecord } from "@/lib/b/types";

import { submitAnswer } from "./actions";

/** 답변이 필요한 질문 모음 (FR-195~197). 한 번 답하고 승인하면 같은 질문의 초안에 모두 반영한다. */
export function AnswerPanel({
  records,
  answers,
  names,
  eventNames,
  canEdit,
  isHead,
  onApplied,
}: {
  /** 모든 행사의 관심사 분석 결과. 이 중 '담당자 답변 필요'만 모은다 */
  records: InterestRecord[];
  answers: Answer[];
  names: Record<string, string>;
  eventNames: Record<string, string>;
  canEdit: boolean;
  isHead: boolean;
  onApplied: (message: string) => void;
}) {
  // 본부장이 승인할 답이 있으면 바로 펼쳐 둔다
  const [open, setOpen] = useState(() => isHead && answers.some((a) => a.status === "draft"));
  const [selected, setSelected] = useState<string | null>(null);
  const waiting = records.filter((r) => r.recommendation.answer_status === "담당자 답변 필요");
  const groups = questionGroups(waiting).sort((a, b) => b.records.length - a.records.length);
  if (!groups.length) return null;
  const total = groups.reduce((n, g) => n + g.records.length, 0);
  const group = groups.find((g) => g.norm === selected) ?? groups[0];
  const pending = (g: QuestionGroup) => answers.find((a) => a.status === "draft" && normalizeText(a.question) === g.norm) ?? null;
  const saved = approvedAnswerFor(group, answers) ?? pending(group);

  return (
    <section aria-label="답변이 필요한 질문" className="rounded-xl border border-ds-warn-600/40 bg-ds-surface">
      <div className="flex items-center justify-between gap-3 rounded-xl bg-ds-warn-50 px-4 py-2.5">
        <p className="text-[13px] font-medium text-ds-warn-600">
          답변이 필요한 질문 {groups.length}종 · 참가 {total}건 (전체 행사) — 한 번 답하면 같은 질문의 초안에 함께 반영됩니다
        </p>
        <button type="button" aria-expanded={open} className={button.secondary} onClick={() => setOpen(!open)}>
          {open ? "접기" : "답변하기"}
        </button>
      </div>
      {open && (
        <div className="grid grid-cols-[minmax(0,380px)_minmax(0,1fr)] gap-4 p-4">
          <ul className="max-h-[360px] overflow-y-auto rounded-lg border border-ds-line">
            {groups.map((g) => (
              <li key={g.norm} className="border-b border-ds-line last:border-b-0">
                <button
                  type="button"
                  aria-current={g.norm === group.norm}
                  onClick={() => setSelected(g.norm)}
                  className={`flex w-full items-start justify-between gap-3 px-3 py-2.5 text-left text-[13px] ${g.norm === group.norm ? "bg-ds-brand-50" : "hover:bg-gray-50"}`}
                >
                  <span className="text-ds-strong">{g.question}</span>
                  <span className="flex shrink-0 items-center gap-1.5">
                    {pending(g) && <Chip tone="info">승인 대기</Chip>}
                    <span className="text-xs text-ds-muted">{g.records.length}건</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <AnswerEditor
            key={`${group.norm}:${saved?.id ?? 0}`}
            group={group}
            saved={saved}
            names={names}
            eventNames={eventNames}
            canEdit={canEdit}
            isHead={isHead}
            onApplied={onApplied}
          />
        </div>
      )}
    </section>
  );
}

function AnswerEditor({
  group,
  saved,
  names,
  eventNames,
  canEdit,
  isHead,
  onApplied,
}: {
  group: QuestionGroup;
  saved: Answer | null;
  names: Record<string, string>;
  eventNames: Record<string, string>;
  canEdit: boolean;
  isHead: boolean;
  onApplied: (message: string) => void;
}) {
  // 담당자가 쓰지 않은 문장이 그대로 승인되지 않도록, 저장된 답이 없으면 빈 칸으로 시작한다
  const [text, setText] = useState(saved?.answer_text ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const askers = group.records.map((r) => `${names[r.participant_id] ?? "이름 없음"} (${eventNames[r.event_id] ?? r.event_id})`);

  async function apply() {
    setBusy(true);
    setError("");
    const r = await submitAnswer({
      question: group.question,
      answerText: text,
      topic: group.records[0].primary_topic,
      articleId: group.article?.id ?? null,
      eventId: group.records[0].event_id,
    });
    setBusy(false);
    if (!r.ok) return setError(r.message);
    onApplied(
      r.data.approved
        ? `승인 완료 · 메일 초안 ${r.data.refreshed}건 갱신, 담당자 확인 ${r.data.resolved}건 해소`
        : "답변을 등록했습니다. 본부장 승인 후 같은 질문의 메일 초안에 반영됩니다.",
    );
  }

  return (
    <div className="min-w-0">
      <p className="rounded-lg bg-ds-neutral px-3.5 py-3 text-sm text-ds-strong">“{group.question}”</p>
      <p className="mt-2 text-xs text-ds-muted">
        물어본 사람: {askers.slice(0, 4).join(", ")}
        {askers.length > 4 ? ` 외 ${askers.length - 4}건` : ""}
      </p>
      {group.article && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-ds-text">
          <span>가까운 발행 글: 「{group.article.title}」 — 질문에 직접 답하는지 확인해 주세요.</span>
          {canEdit && (
            <button type="button" className="font-medium text-ds-brand-600 hover:underline" onClick={() => setText(draftAnswerText(group))}>
              글 안내 문장 넣기
            </button>
          )}
        </div>
      )}
      <textarea
        aria-label="답변 입력"
        value={text}
        readOnly={!canEdit}
        onChange={(e) => setText(e.target.value)}
        placeholder="이 질문에 대한 답을 합니다체로 적어 주세요."
        className="mt-3 min-h-24 w-full resize-y rounded-lg border border-ds-line bg-white px-3.5 py-3 text-sm leading-normal text-ds-strong"
      />
      {error && (
        <div role="alert" className="mt-2 rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      <div className="mt-3 flex items-center justify-end gap-3">
        {saved?.status === "draft" && <span className="text-xs text-ds-muted">{saved.author} 님이 작성 · 본부장 승인 전</span>}
        <button type="button" className={button.primary} disabled={!canEdit || busy || !text.trim()} onClick={() => void apply()}>
          {busy ? "반영 중…" : isHead ? "승인하고 초안에 반영" : "답변 등록 (본부장 승인 요청)"}
        </button>
      </div>
    </div>
  );
}
