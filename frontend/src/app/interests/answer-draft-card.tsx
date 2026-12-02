"use client";

import { useState } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";
import {
  approvedAnswerFor,
  draftAnswerText,
  type QuestionGroup,
} from "@/lib/b/aggregate";
import type { Answer } from "@/lib/b/types";

import { submitAnswer } from "./actions";

export function AnswerDraftCard({
  groups,
  answers,
  eventId,
  canEdit,
  isHead,
  onEvidence,
  onApplied,
}: {
  groups: QuestionGroup[];
  answers: Answer[];
  eventId: string;
  canEdit: boolean;
  isHead: boolean;
  onEvidence: (g: QuestionGroup) => void;
  onApplied: (message: string) => void;
}) {
  const [index, setIndex] = useState(0);
  const group = groups[Math.min(index, groups.length - 1)];
  const approved = group ? approvedAnswerFor(group, answers) : null;
  // 질문(또는 승인된 답변)이 바뀌면 입력 중이던 문구·오류를 새로 시작한다 — key 로 다시 만든다
  return (
    <AnswerEditor
      key={`${eventId}:${group?.norm ?? ""}:${approved?.id ?? 0}`}
      groups={groups}
      group={group}
      approved={approved}
      index={index}
      setIndex={setIndex}
      eventId={eventId}
      canEdit={canEdit}
      isHead={isHead}
      onEvidence={onEvidence}
      onApplied={onApplied}
    />
  );
}

function AnswerEditor({
  groups,
  group,
  approved,
  index,
  setIndex,
  eventId,
  canEdit,
  isHead,
  onEvidence,
  onApplied,
}: {
  groups: QuestionGroup[];
  group: QuestionGroup | undefined;
  approved: Answer | null;
  index: number;
  setIndex: (i: number) => void;
  eventId: string;
  canEdit: boolean;
  isHead: boolean;
  onEvidence: (g: QuestionGroup) => void;
  onApplied: (message: string) => void;
}) {
  const [text, setText] = useState(group ? (approved?.answer_text ?? draftAnswerText(group)) : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const shell = "rounded-xl border border-ds-line bg-ds-surface p-5";
  if (!group) {
    return (
      <section aria-label="질문 답변 초안" className={shell}>
        <h3 className="mb-3.5 text-base font-bold text-ds-strong">질문 답변 초안 (근거 기반)</h3>
        <p className="text-xs text-ds-muted">이 관심사에는 답변이 필요한 참가자 질문이 없습니다.</p>
      </section>
    );
  }

  const g = group; // 아래 비동기 함수 안에서도 undefined 가 아님을 유지
  async function apply() {
    setBusy(true);
    setError("");
    const r = await submitAnswer({
      question: g.question,
      answerText: text,
      topic: g.records[0].primary_topic,
      articleId: g.article?.id ?? null,
      eventId,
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
    <section aria-label="질문 답변 초안" className={shell}>
      <div className="mb-3.5 flex items-center justify-between">
        <h3 className="text-base font-bold text-ds-strong">질문 답변 초안 (근거 기반)</h3>
        {approved ? (
          <Chip tone="info">답변 모음 재사용</Chip>
        ) : group.needsAnswer ? (
          <Chip tone="warn">담당자 답변 필요</Chip>
        ) : null}
      </div>
      {groups.length > 1 && (
        <div className="mb-1 flex items-center gap-1.5 text-xs text-ds-muted">
          <button
            type="button"
            aria-label="이전 질문"
            disabled={index === 0}
            onClick={() => setIndex(index - 1)}
            className="size-6 rounded-md border border-ds-line disabled:opacity-40"
          >
            ‹
          </button>
          질문 {index + 1} / {groups.length} · 같은 질문 {group.records.length}명
          <button
            type="button"
            aria-label="다음 질문"
            disabled={index >= groups.length - 1}
            onClick={() => setIndex(index + 1)}
            className="size-6 rounded-md border border-ds-line disabled:opacity-40"
          >
            ›
          </button>
        </div>
      )}
      <p className="mt-3 mb-1.5 text-xs font-medium text-ds-text">참가자 질문</p>
      <div className="rounded-lg bg-ds-neutral px-3.5 py-3 text-sm">“{group.question}”</div>
      <label htmlFor="answer-draft" className="mt-3 mb-1.5 block text-xs font-medium text-ds-text">
        답변 초안
      </label>
      <textarea
        id="answer-draft"
        value={text}
        readOnly={!canEdit}
        onChange={(e) => setText(e.target.value)}
        className="min-h-16 w-full resize-y rounded-lg border border-ds-line px-3.5 py-3 text-sm leading-normal text-ds-strong"
      />
      <div className="mt-3 flex flex-wrap gap-2">
        {approved ? (
          <Chip tone="brand">근거: 승인된 답변</Chip>
        ) : group.article ? (
          <Chip tone="brand">근거: 발행 글 1</Chip>
        ) : null}
        {group.needsAnswer && !approved && (
          <Chip tone="warn">
            {group.article ? "질문에 직접 답하는지 확인 → 담당자 확인" : "관련 발행 글 없음 → 담당자 확인"}
          </Chip>
        )}
      </div>
      {error && (
        <div role="alert" className="mt-2.5 rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      {!canEdit && (
        <div className="mt-2.5 rounded-lg bg-ds-neutral px-3 py-2 text-xs text-ds-text">
          영업팀장 권한으로는 답변을 등록할 수 없습니다.
        </div>
      )}
      <div className="mt-3.5 flex justify-end gap-2">
        <button type="button" className={`${button.secondary} h-10`} onClick={() => onEvidence(group)}>
          근거 보기
        </button>
        <button
          type="button"
          className={`${button.primary} h-10`}
          onClick={() => void apply()}
          disabled={!canEdit || busy || !text.trim()}
          title={isHead ? undefined : "본부장 승인 후 메일 초안에 반영됩니다"}
        >
          {busy ? "반영 중…" : "초안에 반영"}
        </button>
      </div>
    </section>
  );
}
