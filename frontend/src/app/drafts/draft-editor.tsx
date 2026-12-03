"use client";

import { useEffect, useRef, useState } from "react";

import { Chip, field } from "@/components/chip";
import { button } from "@/components/ds";
import { fmtSchedule, maskedTo, type Names, type Row } from "@/lib/b/drafts";
import type { Draft, DraftPreview } from "@/lib/b/types";

import { saveDraft } from "./actions";

/** "이음러닝 마케팅본부장 김본부 <a@b>" → "김본부 <a@b> (가상)" (직함은 칸 폭 때문에 줄이고, 실제 발송이 아님을 표시) */
function senderText(from: string): string {
  const email = from.match(/<(.*)>/)?.[1] ?? "";
  const name =
    from
      .replace(/\s*<.*>/, "")
      .replace(/^이음러닝\s*(마케팅본부장)?\s*/, "")
      .trim() || "이음러닝";
  return `${name} <${email}> (가상)`;
}

export function DraftEditor({
  row,
  preview,
  names,
  canEdit,
  onSaved,
  onGenerate,
}: {
  row: Row | null;
  preview: DraftPreview | null;
  names: Names;
  canEdit: boolean;
  onSaved: () => void;
  onGenerate: () => void;
}) {
  const d = row?.draft ?? null;
  const shell = "rounded-xl border border-ds-line bg-ds-surface p-5";
  if (!row) return <section className={shell}><p className="text-xs text-ds-muted">왼쪽에서 대상을 선택하세요.</p></section>;
  if (!d) {
    return (
      <section aria-label="초안" className={shell}>
        <p className="text-xs text-ds-muted">이 대상에게는 메일 초안이 없습니다.</p>
        <div className="mt-2.5 rounded-lg bg-ds-canvas px-3 py-2 text-xs text-ds-text">{row.sub}</div>
        {row.kind === "missing" && canEdit && (
          <div className="mt-3.5">
            <button type="button" className={button.primary} onClick={onGenerate}>
              초안 다시 생성
            </button>
          </div>
        )}
      </section>
    );
  }
  // 초안(id·버전)이 바뀌면 입력 중이던 제목·본문을 새로 시작한다 — key 로 다시 만든다
  return <DraftForm key={`${d.id}-${d.version}`} d={d} preview={preview} names={names} canEdit={canEdit} onSaved={onSaved} />;
}

const NEEDS_ANSWER = "[담당자 답변 필요]"; // 백엔드 ai/validators/writing_policy.NEEDS_ANSWER_MARK 와 같은 표시

/** 담당자가 답을 써야 하는 부분만 눈에 띄게 따로 보여 줍니다. 저장하면 본문의 '[담당자 답변 필요]' 문단이 답변으로 바뀝니다. */
function AnswerSection({
  body,
  locked,
  busy,
  onSubmit,
}: {
  body: string;
  locked: boolean;
  busy: boolean;
  onSubmit: (nextBody: string) => void;
}) {
  const [answer, setAnswer] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const question = body.match(/“([^”]+)”/)?.[1];

  useEffect(() => {
    if (locked) return;
    input.current?.scrollIntoView?.({ block: "center" });
    input.current?.focus({ preventScroll: true });
  }, [locked]);

  function apply() {
    const next = body
      .split("\n\n")
      .map((paragraph) => (paragraph.includes(NEEDS_ANSWER) ? answer.trim() : paragraph))
      .join("\n\n");
    onSubmit(next);
  }

  return (
    <section aria-label="담당자 답변" className="mt-3.5 rounded-xl border-2 border-ds-warn-600 bg-ds-warn-50 p-4">
      <p className="flex items-center gap-2 text-sm font-bold text-ds-warn-600">
        <span className="rounded-full bg-ds-warn-600 px-2 py-0.5 text-[11px] text-white">답변 필요</span>
        담당자가 답해야 하는 부분
      </p>
      {question && <p className="mt-2 text-sm font-medium text-ds-strong">질문 “{question}”</p>}
      {locked ? (
        <p className="mt-2 text-xs text-ds-text">이 초안은 수정할 수 없는 상태입니다. 아래 사유를 확인해 주세요.</p>
      ) : (
        <>
          <textarea
            ref={input}
            aria-label="답변 입력"
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
            placeholder="확인한 사실만 합니다체로 작성해 주세요."
            className="mt-2 min-h-[90px] w-full resize-y rounded-[10px] border border-ds-warn-600 bg-ds-surface px-3 py-2 text-sm leading-[1.55] focus:outline-2 focus:outline-ds-warn-600"
          />
          <div className="mt-2 flex items-center justify-between gap-3">
            <p className="text-xs text-ds-text">저장하면 본문의 {NEEDS_ANSWER} 문단이 이 답변으로 바뀌고 다시 검사합니다.</p>
            <button type="button" className={`${button.primary} shrink-0`} disabled={!answer.trim() || busy} onClick={apply}>
              {busy ? "저장 중…" : "답변 넣고 저장"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

function DraftForm({
  d,
  preview,
  names,
  canEdit,
  onSaved,
}: {
  d: Draft;
  preview: DraftPreview | null;
  names: Names;
  canEdit: boolean;
  onSaved: () => void;
}) {
  const [subject, setSubject] = useState(d.subject);
  const [body, setBody] = useState(d.body);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const shell = "rounded-xl border border-ds-line bg-ds-surface p-5";

  const locked = !!d.sent_at || d.status === "excluded" || !canEdit;
  const dirty = subject !== d.subject || body !== d.body;
  const label = "mt-3.5 mb-1.5 block text-xs font-medium text-ds-text";

  async function save(nextBody = body) {
    setBusy(true);
    setError("");
    const r = await saveDraft(d.id, subject, nextBody);
    setBusy(false);
    if (r.ok) onSaved();
    else setError(r.message);
  }

  return (
    <section aria-label="초안" className={shell}>
      <label htmlFor="f-from" className="mb-1.5 block text-xs font-medium text-ds-text">발신자</label>
      <input id="f-from" readOnly className={field} value={preview ? senderText(preview.from) : ""} />
      <label htmlFor="f-to" className={label}>받는 사람</label>
      <input id="f-to" readOnly className={field} value={preview ? maskedTo(preview.to, d.participant_id, names) : ""} />
      <label htmlFor="f-subject" className={label}>제목</label>
      <input id="f-subject" className={field} value={subject} readOnly={locked} onChange={(e) => setSubject(e.target.value)} />
      {body.includes(NEEDS_ANSWER) && (
        <AnswerSection
          body={body}
          locked={locked}
          busy={busy}
          onSubmit={(next) => {
            setBody(next);
            void save(next);
          }}
        />
      )}
      <label htmlFor="f-body" className={label}>본문</label>
      <textarea
        id="f-body"
        className={`${field} min-h-[190px] resize-y leading-[1.55]`}
        value={body}
        readOnly={locked}
        onChange={(e) => setBody(e.target.value)}
      />
      <p className="mt-2 text-xs leading-[18px] text-ds-muted">
        본문의 {"{{호칭}}"}·{"{{발신자}}"}는 미리보기에서만 실제 이름으로 바뀝니다. 이름·이메일은 목록과 이 화면에 저장하지 않습니다.
      </p>

      <div className="mt-3 flex flex-wrap gap-2">
        <Chip>v{d.version}{d.edited_by ? ` · ${d.edited_by} 수정` : ""}</Chip>
        {d.scheduled_send_at && <Chip>발송 예정 {fmtSchedule(d.scheduled_send_at)}</Chip>}
        {d.sent_at ? (
          <Chip tone="teal">보냄(가상) {fmtSchedule(d.sent_at.replace(" ", "T"))}</Chip>
        ) : d.approved_at ? (
          <Chip tone="brand">승인됨 · {d.approved_by}</Chip>
        ) : d.status === "ready" ? (
          <Chip tone="warn">승인 전</Chip>
        ) : null}
        {d.delay_reason && <Chip tone="danger">{d.delay_reason} {d.overdue_days}일</Chip>}
      </div>
      {d.reasons.length > 0 && (
        <ul aria-label="담당자 확인 사유" className="mt-2.5 grid gap-1 text-xs text-ds-warn-600">
          {d.reasons.map((r) => (
            <li key={r}>• {r}</li>
          ))}
        </ul>
      )}
      {error && (
        <div role="alert" className="mt-2.5 rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">{error}</div>
      )}
      {!canEdit && <div className="mt-2.5 rounded-lg bg-ds-canvas px-3 py-2 text-xs text-ds-text">영업팀장 권한으로는 수정할 수 없습니다.</div>}
      {d.sent_at && <div className="mt-2.5 rounded-lg bg-ds-canvas px-3 py-2 text-xs text-ds-text">가상 발송이 끝난 초안은 수정·재생성할 수 없습니다.</div>}
      <div className="mt-3.5 flex justify-end">
        <button type="button" className={button.secondary} disabled={locked || !dirty || busy} onClick={() => void save()}>
          {busy ? "저장 중…" : "수정 저장"}
        </button>
      </div>
    </section>
  );
}
