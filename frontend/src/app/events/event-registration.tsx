"use client";

import { startTransition, useActionState, useState } from "react";

import { button } from "@/components/ds";

import { registerEvent } from "./actions";

const input = "h-10 rounded-lg border border-ds-line bg-white px-3 text-sm";

export function EventRegistration() {
  const [open, setOpen] = useState(false);
  const [registeredId, setRegisteredId] = useState("");

  return (
    <div className="flex items-center gap-3">
      {registeredId && <p role="status" className="text-sm text-ds-brand-600">{registeredId} 행사를 등록했습니다.</p>}
      <button type="button" className={button.primary + " px-4 py-2"} onClick={() => setOpen(true)}>
        + 행사 등록
      </button>
      {open && (
        <RegistrationDialog
          onClose={() => setOpen(false)}
          onRegistered={(eventId) => {
            setRegisteredId(eventId);
            setOpen(false);
          }}
        />
      )}
    </div>
  );
}

function RegistrationDialog({ onClose, onRegistered }: {
  onClose: () => void;
  onRegistered: (eventId: string) => void;
}) {
  const [message, submit, pending] = useActionState(async (_: string, form: FormData) => {
    try {
      const result = await registerEvent(form);
      if (result.eventId) onRegistered(result.eventId);
      return result.message ?? "";
    } catch {
      return "행사를 등록하지 못했습니다. 연결 상태를 확인해 주세요.";
    }
  }, "");

  return (
    <dialog
      ref={(node) => { if (node && !node.open) node.showModal(); }}
      onCancel={(event) => {
        event.preventDefault();
        if (!pending) onClose();
      }}
      aria-labelledby="event-registration-title"
      className="m-auto w-full max-w-lg rounded-2xl border border-ds-line bg-ds-surface p-6 text-ds-text backdrop:bg-black/30"
    >
      <h2 id="event-registration-title" className="text-lg font-bold text-ds-strong">행사 등록</h2>
      <form className="mt-4 flex flex-col gap-3" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        startTransition(() => submit(form));
      }}>
        <fieldset disabled={pending} className="flex flex-col gap-3 text-sm">
          <label className="flex flex-col gap-1">행사명<input className={input} name="name" required maxLength={200} /></label>
          <div className="grid grid-cols-2 gap-3">
            <label className="flex flex-col gap-1">개최일<input className={input} name="event_date" type="date" required /></label>
            <label className="flex flex-col gap-1">유형<input className={input} name="event_type" required maxLength={100} /></label>
          </div>
          <label className="flex flex-col gap-1">
            진행 방식
            <select className={input} name="event_format" defaultValue="" required>
              <option value="" disabled>진행 방식 선택</option>
              <option value="오프라인">오프라인</option>
              <option value="온라인">온라인</option>
            </select>
          </label>
          <label className="flex flex-col gap-1">참가자 인원<input className={input} name="participant_count" type="number" min={0} max={2147483647} step={1} required /></label>
          <label className="flex flex-col gap-1">발표 자료 링크 (선택)<input className={input} name="materials_url" type="url" /></label>
          <label className="flex flex-col gap-1">설문 링크 (선택)<input className={input} name="survey_url" type="url" /></label>
        </fieldset>
        {message && <p role="alert" className="text-sm text-ds-danger-500">{message}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" disabled={pending} className={button.secondary} onClick={onClose}>취소</button>
          <button type="submit" disabled={pending} className={button.primary + " px-4 py-2"}>{pending ? "등록 중…" : "등록"}</button>
        </div>
      </form>
    </dialog>
  );
}
