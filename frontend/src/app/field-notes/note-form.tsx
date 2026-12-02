"use client";

// Figma 노드 15:1325(참가자), 15:1329(대화·질문), 15:1338(약속), 15:1347(안내), 15:1349(버튼)
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { button, Caret } from "@/components/ds";

import { saveFieldNote } from "./actions";

const box =
  "w-full rounded-lg border border-ds-line bg-ds-surface px-3 text-sm placeholder:text-ds-muted focus:border-ds-brand-500 focus:outline-none";

function Field({
  label,
  className = "",
  children,
}: {
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <label className={`flex min-w-0 flex-col gap-1.5 ${className}`}>
      <span className="text-xs font-medium">{label}</span>
      {children}
    </label>
  );
}

export function NoteForm({
  eventId,
  participants,
  selectedId,
  variant = "mobile",
}: {
  eventId: string;
  participants: { id: string; label: string }[];
  selectedId: string;
  /** web: 카드 안에서 버튼을 오른쪽에 모읍니다. */
  variant?: "mobile" | "web";
}) {
  const web = variant === "web";
  const router = useRouter();
  const [participantId, setParticipantId] = useState(selectedId);
  const [conversation, setConversation] = useState("");
  const [question, setQuestion] = useState("");
  const [assignee, setAssignee] = useState("");
  const [due, setDue] = useState("");
  const [notice, setNotice] = useState<{ error: boolean; text: string }>();
  const [pending, startTransition] = useTransition();

  const selected = participants.find((p) => p.id === participantId);

  function save() {
    setNotice(undefined);
    startTransition(async () => {
      try {
        const result = await saveFieldNote({
          eventId,
          participantId,
          conversation,
          question,
          assignee,
          due,
        });
        if (!result.ok) {
          setNotice({ error: true, text: result.message });
          return;
        }
        setConversation("");
        setQuestion("");
        setAssignee("");
        setDue("");
        setNotice({ error: false, text: "메모를 저장했습니다." });
        router.refresh();
      } catch {
        setNotice({ error: true, text: "메모를 저장하지 못했습니다." });
      }
    });
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        save();
      }}
      className="flex flex-col gap-3.5"
    >
      <Field label="참가자">
        <span className="relative flex h-10 items-center rounded-lg border border-ds-line bg-ds-surface px-3 text-sm focus-within:border-ds-brand-500">
          <span
            className={`min-w-0 flex-1 truncate ${selected ? "" : "text-ds-muted"}`}
          >
            {selected?.label ?? "참가자를 선택해 주세요"} <Caret />
          </span>
          {/* 모양은 디자인대로 두고, 투명한 select를 겹쳐 선택하게 합니다. */}
          <select
            value={participantId}
            onChange={(e) => setParticipantId(e.target.value)}
            aria-label="참가자"
            className="absolute inset-0 cursor-pointer opacity-0"
          >
            <option value="">참가자를 선택해 주세요</option>
            {participants.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
        </span>
      </Field>

      <div className="flex flex-col gap-2.5">
        <Field label="대화 내용">
          <textarea
            rows={1}
            value={conversation}
            onChange={(e) => setConversation(e.target.value)}
            placeholder="교육 도입 비용, 운영 사례 문의"
            className={`${box} [field-sizing:content] min-h-[43px] resize-none py-3`}
          />
        </Field>
        <Field label="현장 질문">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="“사내 교육 비용은 어느 정도?”"
            className={`${box} h-10`}
          />
        </Field>
      </div>

      <div className="flex gap-2">
        <Field label="약속 담당자" className="flex-1">
          <input
            value={assignee}
            onChange={(e) => setAssignee(e.target.value)}
            placeholder="이운영"
            className={`${box} h-10`}
          />
        </Field>
        <Field label="기한" className="flex-1">
          <input
            value={due}
            onChange={(e) => setDue(e.target.value)}
            placeholder="12.03"
            inputMode="decimal"
            className={`${box} h-10`}
          />
        </Field>
      </div>

      <p className="rounded-lg bg-ds-warn-50 p-2.5 text-xs">
        ‘예산’은 들은 단어로 추정 표시됩니다 · AI 요약은 선택
      </p>

      {/* 처리 결과 안내(디자인에는 없는 문구) */}
      <div role="status" className="empty:hidden">
        {(pending || notice) && (
          <p
            className={`text-xs ${notice?.error && !pending ? "text-ds-danger-500" : "text-ds-brand-600"}`}
          >
            {pending ? "저장 중…" : notice?.text}
          </p>
        )}
      </div>

      <div className={`flex items-center gap-2 ${web ? "justify-end" : ""}`}>
        {/* 서버에 초안 저장 기능이 없어 모양만 둡니다. */}
        <button
          type="button"
          className={`${button.secondary} ${web ? "" : "flex-1"}`}
        >
          임시 저장
        </button>
        <button
          type="submit"
          className={`${button.primary} ${web ? "" : "flex-1"}`}
          disabled={pending || !participantId}
        >
          저장
        </button>
      </div>
    </form>
  );
}
