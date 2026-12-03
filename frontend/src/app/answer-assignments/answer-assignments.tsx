"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import { Chip, field, select } from "@/components/chip";
import { button } from "@/components/ds";
import type { Role } from "@/lib/b/role";
import {
  ASSIGNEE_LABEL,
  assigneeText,
  countAnswers,
  eventsOf,
  filterAnswers,
  type AssigneeRole,
  type NeededAnswer,
} from "@/lib/c/answers";

import { assignAnswer, unassignAnswer } from "./actions";

// 답변 담당 (FR-199): 답이 필요한 답변 메일 → 기본은 운영 매니저가 먼저 쓰고, 못 쓰면 본부장이 담당을 지정한다.
// 쓴 답은 메일 초안의 '답변이 필요한 질문'에서 답변 모음에 저장되고, 승인된 답이 달리면 이 목록에서 사라진다.

type Notice = { ok: boolean; text: string } | null;

export function AnswerAssignments({ rows, role }: { rows: NeededAnswer[]; role: Role }) {
  const router = useRouter();
  const [eventId, setEventId] = useState("");
  const [mine, setMine] = useState(false);
  const [target, setTarget] = useState<NeededAnswer | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [dialogError, setDialogError] = useState<string | null>(null);   // 팝업 안에 보여 준다 (팝업 뒤 목록 위에 두면 가려진다)
  const [busy, start] = useTransition();
  const head = role === "head";
  const counts = countAnswers(rows);
  const shown = useMemo(
    () => filterAnswers(rows, eventId, mine && role !== "head" ? (role as AssigneeRole) : null),
    [rows, eventId, mine, role],
  );
  const events = eventsOf(rows);

  const release = (r: NeededAnswer) =>
    start(async () => {
      const res = await unassignAnswer(r.draft_id);
      setNotice(
        res.ok
          ? { ok: true, text: "지정을 풀었습니다. 다시 운영 매니저가 먼저 씁니다." }
          : { ok: false, text: res.message },
      );
      if (res.ok) router.refresh();
    });

  const save = (role: AssigneeRole, name: string, note: string) =>
    start(async () => {
      if (!target) return;
      const res = await assignAnswer(target.draft_id, role, name, note);
      if (!res.ok) return setDialogError(res.message);
      setNotice({ ok: true, text: `${ASSIGNEE_LABEL[role]}에게 답 작성을 맡겼습니다.` });
      setTarget(null);
      router.refresh();
    });

  return (
    <>
      <div className="flex items-end justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-bold text-ds-strong">답변 담당</h1>
          <p className="text-[13px] text-ds-muted">
            질문을 남긴 수신 미동의 참석자에게 보낼 답변 메일의 답을 누가 쓰는지 정합니다
          </p>
        </div>
      </div>

      {/* FR-199 답은 매니저가 먼저 쓰고, 못 쓰면 본부장이 담당을 지정한다 */}
      <p className="rounded-[10px] bg-ds-neutral px-3.5 py-2.5 text-[13px] text-ds-muted">
        {head
          ? "지정이 없으면 운영 매니저가 먼저 씁니다. 매니저가 못 쓰는 답은 운영 매니저나 영업팀장에게 맡길 수 있고, 쓴 답은 답변 모음에 저장돼 같은 질문에 다시 쓰입니다."
          : role === "ops"
            ? "지정이 없는 답은 운영 매니저가 먼저 씁니다. 못 쓰는 답은 본부장이 다른 담당을 지정합니다."
            : "본부장이 영업팀장에게 지정한 질문만 보입니다. 질문 내용만 보이고 보낸 사람은 가려집니다."}
      </p>

      <div className="grid grid-cols-3 gap-4">
        <Kpi label="답이 필요한 질문" value={counts.total} />
        <Kpi label="운영 매니저 담당" value={counts.ops} />
        <Kpi label="영업팀장 담당" value={counts.sales} />
      </div>

      {notice && (
        <p
          role={notice.ok ? "status" : "alert"}
          className={`rounded-[10px] px-3.5 py-3 text-sm ${notice.ok ? "bg-ds-brand-50 text-ds-brand-600" : "bg-ds-danger-50 text-red-700"}`}
        >
          {notice.text}
        </p>
      )}

      <section className="flex flex-col rounded-xl border border-ds-line bg-ds-surface">
        <div className="flex items-center justify-between border-b border-ds-line px-5 py-3">
          <h2 className="text-base font-bold text-ds-strong">
            답이 필요한 질문 <span className="font-normal text-ds-muted">{shown.length}</span>
          </h2>
          <div className="flex items-center gap-3">
            {role === "ops" && (
              <label className="flex items-center gap-1.5 text-[13px] text-ds-text">
                <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />
                내 담당만
              </label>
            )}
            {events.length > 1 && (
              <select aria-label="행사" className={select} value={eventId} onChange={(e) => setEventId(e.target.value)}>
                <option value="">모든 행사</option>
                {events.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.name}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        {shown.length === 0 ? (
          <p className="px-5 py-10 text-center text-sm text-ds-muted">
            {rows.length === 0 ? "답이 필요한 질문이 없습니다." : "조건에 맞는 질문이 없습니다."}
          </p>
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="text-xs text-ds-muted">
              <tr className="border-b border-ds-line">
                <th className="px-5 py-2.5">질문</th>
                <th className="w-48">행사</th>
                {role !== "sales" && <th className="w-44">보낸 사람</th>}
                <th className="w-52">담당</th>
                <th className="w-48 pr-5 text-right">{head ? "담당 지정" : "답 쓰기"}</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.draft_id} className="border-b border-ds-line align-top last:border-b-0">
                  <td className="px-5 py-3 pr-4 text-ds-strong">
                    {r.question ?? "—"}
                    {r.note && <p className="mt-1 text-xs text-ds-muted">메모 · {r.note}</p>}
                  </td>
                  <td className="py-3 pr-3 text-ds-text">{r.event_name ?? r.event_id ?? "—"}</td>
                  {role !== "sales" && (
                    <td className="py-3 pr-3 text-ds-text">
                      {r.name ?? "—"}
                      {r.company && <p className="text-xs text-ds-muted">{r.company}</p>}
                    </td>
                  )}
                  <td className="py-3 pr-3">
                    <Chip tone={r.assignee_role === "sales" ? "violet" : "brand"}>{assigneeText(r)}</Chip>
                    {!r.assigned && <p className="mt-1 text-xs text-ds-muted">지정 없음 · 기본 담당</p>}
                  </td>
                  <td className="py-3 pr-5 text-right">
                    {head ? (
                      <div className="flex justify-end gap-2">
                        <button type="button" className={button.secondary} disabled={busy} onClick={() => { setDialogError(null); setTarget(r); }}>
                          {r.assigned ? "담당 변경" : "담당 지정"}
                        </button>
                        {r.assigned && (
                          <button type="button" className={button.text} disabled={busy} onClick={() => release(r)}>
                            지정 풀기
                          </button>
                        )}
                      </div>
                    ) : (
                      <Link href={`/drafts?tab=answer${r.event_id ? `&event=${r.event_id}` : ""}`} className="text-sm font-medium text-ds-brand-600">
                        답 쓰러 가기
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {target && <AssignDialog target={target} busy={busy} error={dialogError} onCancel={() => setTarget(null)} onSave={save} />}
    </>
  );
}

function Kpi({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex flex-col gap-1 rounded-xl border border-ds-line bg-ds-surface px-5 py-4">
      <p className="text-xs text-ds-muted">{label}</p>
      <p className="text-2xl font-bold text-ds-strong">{value}</p>
    </div>
  );
}

/** 담당 지정: 운영 매니저·영업팀장 중 하나, 담당자 이름·메모는 선택 */
function AssignDialog({
  target,
  busy,
  error,
  onCancel,
  onSave,
}: {
  target: NeededAnswer;
  busy: boolean;
  error: string | null;
  onCancel: () => void;
  onSave: (role: AssigneeRole, name: string, note: string) => void;
}) {
  const [role, setRole] = useState<AssigneeRole>(target.assignee_role === "ops" && !target.assigned ? "sales" : target.assignee_role);
  const [name, setName] = useState(target.assignee_name ?? "");
  const [note, setNote] = useState(target.note ?? "");
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30" onClick={onCancel}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="답 담당 지정"
        onClick={(e) => e.stopPropagation()}
        className="flex w-[480px] flex-col gap-4 rounded-xl bg-ds-surface p-6 shadow-xl"
      >
        <h2 className="text-lg font-bold text-ds-strong">답 담당 지정</h2>
        <p className="rounded-lg bg-ds-neutral px-3.5 py-3 text-[13px] text-ds-text">{target.question ?? "—"}</p>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium text-ds-strong">담당</legend>
          {(["ops", "sales"] as const).map((r) => (
            <label key={r} className="flex items-center gap-2 text-sm text-ds-text">
              <input type="radio" name="assignee-role" checked={role === r} onChange={() => setRole(r)} />
              {ASSIGNEE_LABEL[r]}
            </label>
          ))}
        </fieldset>
        <label className="flex flex-col gap-1 text-sm font-medium text-ds-strong">
          담당자 이름 (선택)
          <input className={field} value={name} maxLength={64} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium text-ds-strong">
          메모 (선택)
          <textarea rows={2} className="rounded-lg border border-ds-line p-3 text-sm font-normal" value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
        {error && (
          <p role="alert" className="rounded-lg bg-ds-danger-50 px-3.5 py-2.5 text-[13px] text-red-700">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" className={button.secondary} onClick={onCancel}>
            취소
          </button>
          <button type="button" className={button.primary} disabled={busy} onClick={() => onSave(role, name, note)}>
            지정
          </button>
        </div>
      </div>
    </div>
  );
}
