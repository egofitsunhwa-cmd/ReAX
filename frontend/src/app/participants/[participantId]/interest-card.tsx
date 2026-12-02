"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Badge, button } from "@/components/ds";
import type { InterestProfile, InterestRecord } from "@/lib/b/types";

import { editInterest } from "../../interests/actions";

const TYPE_LABEL = { explicit: "명시", inferred: "추정", unconfirmed: "미확인" } as const;

/** 참가자 상세 "관심사 추출 (Q-01)": 대표·보조 관심사, 판단 근거, 담당자 수정 (FR-041~043) */
export function InterestCard({
  profile,
  message,
  records,
  topics,
  canEdit,
}: {
  profile: InterestProfile | null;
  message: string;
  records: InterestRecord[];
  topics: string[];
  canEdit: boolean;
}) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const target = records[0]; // 가장 최근 행사의 분석 결과를 수정한다
  const [topic, setTopic] = useState(target?.primary_topic ?? "");
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function save() {
    if (!target) return;
    setBusy(true);
    setMsg("");
    const r = await editInterest(target.participant_id, target.event_id, topic, note);
    setBusy(false);
    if (!r.ok) return setMsg(r.message);
    setEditing(false);
    router.refresh();
  }

  const main = profile?.interests.find((i) => i.role === "primary") ?? profile?.interests[0];
  const others = profile?.interests.filter((i) => i !== main) ?? [];
  return (
    <section aria-label="관심사 추출" className="flex min-w-0 flex-1 flex-col gap-3.5 rounded-xl border border-ds-line bg-ds-surface p-5">
      <div className="flex items-center gap-2">
        <h2 className="min-w-0 flex-1 text-base font-bold text-ds-strong">관심사 추출 (Q-01)</h2>
        {canEdit && target && !editing && (
          <button type="button" className={button.text} onClick={() => setEditing(true)}>
            수정
          </button>
        )}
      </div>

      {!profile || !main ? (
        <p className="text-sm text-ds-muted">{message}</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">{main.topic}</Badge>
            <Badge tone={main.evidence_type === "explicit" ? "info" : "neutral"}>{TYPE_LABEL[main.evidence_type]}</Badge>
            {main.manually_set && <Badge tone="info">담당자 지정</Badge>}
            {main.requires_review && <Badge tone="warn">담당자 확인 필요</Badge>}
            {others.map((o) => (
              <Badge key={o.interest_id}>{o.topic}</Badge>
            ))}
          </div>

          <div className="flex flex-col gap-1.5">
            <p className="text-xs font-medium text-ds-text">판단 근거</p>
            {main.evidence.length ? (
              <ul className="flex flex-col gap-1.5">
                {main.evidence.slice(0, 4).map((e) => (
                  <li key={e.record_id} className="text-xs leading-normal text-ds-text">
                    <span className="mr-1.5 rounded bg-ds-neutral px-1.5 py-px text-[11px] text-ds-muted">
                      {e.kind === "question" ? "사전 질문" : "설문"} · {e.event_id}
                    </span>
                    <q className="text-ds-strong">{e.quote}</q>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-ds-muted">{main.inferred_basis.length ? `추정 근거: ${main.inferred_basis.join(" · ")}` : "근거 기록 없음"}</p>
            )}
            <p className="text-xs text-ds-muted">
              질문 {main.question_record_count}건 · 설문 {main.survey_count}건 · 서로 다른 행사 {main.distinct_question_events}곳
              {main.repeated_records ? " (반복)" : ""}
            </p>
            {main.edit_note && <p className="text-xs text-ds-muted">수정 사유: {main.edit_note} ({main.edited_by})</p>}
          </div>
          {main.review_reasons.map((r) => (
            <p key={r} className="text-xs text-ds-warn-600">• {r}</p>
          ))}
        </>
      )}

      {editing && target && (
        <div className="grid grid-cols-[1fr_1fr_auto_auto] gap-2 border-t border-ds-line pt-3">
          <select aria-label="관심사 수정" value={topic} onChange={(e) => setTopic(e.target.value)} className="h-8 min-w-0 rounded-lg border border-ds-line px-2 text-[13px]">
            {[...new Set([target.primary_topic, ...topics])].map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
          <input aria-label="수정 사유" placeholder="수정 사유(선택)" value={note} onChange={(e) => setNote(e.target.value)} className="h-8 min-w-0 rounded-lg border border-ds-line px-2 text-[13px]" />
          <button type="button" className={`${button.secondary} !h-8 !px-3 !text-[13px]`} disabled={busy || topic === target.primary_topic} onClick={() => void save()}>
            저장
          </button>
          <button type="button" className={button.text} onClick={() => setEditing(false)}>
            취소
          </button>
        </div>
      )}
      {editing && target && <p className="text-xs text-ds-muted">{target.event_id} 분석 결과를 수정합니다. 수정 이력이 남습니다.</p>}
      {msg && <p role="alert" className="rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">{msg}</p>}
      <p className="text-xs text-ds-muted">우선순위: 사전 질문 &gt; 설문 &gt; 직함 &gt; 행사</p>
    </section>
  );
}
