"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Badge, button } from "@/components/ds";
import type { InterestProfile, InterestRecord } from "@/lib/b/types";

import { editInterest } from "../../interests/actions";

const named = (text: string, names: Record<string, string>) => text.replace(/\bE\d{2}\b/g, (c) => names[c] ?? c);

const SOURCE_LABEL: Record<string, string> = {
  pre_question: "사전 질문",
  known_question: "사전 질문",
  survey_q5: "설문",
  job_title: "직함",
  event_type: "참석 행사",
};

/** 누적 프로필이 없을 때 행사별 분석 결과를 보여 준다. 질문·설문이 없는 참가자는 직함·참석 행사 추정 (FR-038·039) */
function InferredInterest({ record, eventNames }: { record: InterestRecord; eventNames: Record<string, string> }) {
  const others = [...new Set(record.tags.map((t) => t.topic))].filter((t) => t !== record.primary_topic);
  const inferred = record.tags.every((t) => t.inferred); // 모두 직함·행사에서 나온 추정인가
  return (
    <>
      <div className="flex flex-col gap-1.5">
        <p className="text-xs text-ds-muted">대표 관심사</p>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="brand">{record.primary_topic}</Badge>
          <span className="text-xs text-ds-text">{record.edited_by ? `담당자가 직접 정함 (${record.edited_by})` : inferred ? "직함·참석 행사로 추정" : "질문·설문에서 확인됨"}</span>
          {record.needs_review && <Badge tone="warn">담당자 확인 필요</Badge>}
        </div>
      </div>
      {others.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <p className="text-xs text-ds-muted">그 밖의 관심사 후보</p>
          <div className="flex flex-wrap gap-2">
            {others.map((t) => (
              <Badge key={t}>{t}</Badge>
            ))}
          </div>
        </div>
      )}
      <div className="flex flex-col gap-1.5 rounded-lg bg-ds-neutral p-3">
        <p className="text-xs font-medium text-ds-text">이렇게 판단한 근거</p>
        {inferred && <p className="text-xs text-ds-muted">남긴 질문이나 설문 답이 없어 아래 정보로 추정했습니다.</p>}
        <ul className="flex flex-col gap-1">
          {record.tags.map((t) => (
            <li key={`${t.source}-${t.topic}`} className="text-xs text-ds-text">
              <span className="mr-1.5 text-ds-muted">{eventNames[record.event_id] ?? record.event_id} {SOURCE_LABEL[t.source] ?? t.source}</span>
              {t.evidence} → {t.topic}
            </li>
          ))}
        </ul>
      </div>
      {record.review_reasons.map((r) => (
        <p key={r} className="text-xs text-ds-warn-600">• {named(r, eventNames)}</p>
      ))}
    </>
  );
}

/** 참가자 상세 "관심사 추출": 대표·보조 관심사, 판단 근거, 담당자 수정 (FR-041~043) */
export function InterestCard({
  profile,
  message,
  records,
  topics,
  canEdit,
  eventNames = {},
}: {
  profile: InterestProfile | null;
  message: string;
  records: InterestRecord[];
  topics: string[];
  canEdit: boolean;
  /** 행사 코드 → 행사 이름 */
  eventNames?: Record<string, string>;
}) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [targetEvent, setTargetEvent] = useState("");
  // 기본은 가장 최근 행사. 담당자 확인이 남은 행사가 있으면 그 행사를 먼저 고른다
  const target = records.find((r) => r.event_id === targetEvent) ?? records.find((r) => r.needs_review) ?? records[0];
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
  // 담당자가 대표 관심사를 직접 정한 경우에도, AI 가 질문·설문에서 찾은 결과는 따로 보여 준다
  const aiFound = main?.manually_set ? profile?.interests.find((i) => i.evidence.length > 0) : undefined;
  const shown = aiFound ?? main;
  return (
    <section aria-label="관심사 추출" className="flex min-w-0 flex-1 flex-col gap-3.5 rounded-xl border border-ds-line bg-ds-surface p-5">
      <div className="flex items-center gap-2">
        <h2 className="min-w-0 flex-1 text-base font-bold text-ds-strong">관심사 추출</h2>
        {records.length > 0 && <Badge tone={records.some((r) => r.engine === "rules+llm") ? "info" : "neutral"}>{records.some((r) => r.engine === "rules+llm") ? "AI 판단" : "규칙 판단"}</Badge>}
        {canEdit && target && !editing && (
          <button type="button" className={button.text} onClick={() => {
              setTargetEvent(target.event_id); // 저장 뒤 화면이 새로 와도 고르던 행사를 유지한다
              setTopic(target.primary_topic);
              setEditing(true);
            }}>
            수정
          </button>
        )}
      </div>

      {!profile || !main || !shown ? (
        target ? (
          <InferredInterest record={target} eventNames={eventNames} />
        ) : (
          <p className="text-sm text-ds-muted">{message}</p>
        )
      ) : (
        <>
          <div className="flex flex-col gap-1.5">
            <p className="text-xs text-ds-muted">대표 관심사</p>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="brand">{main.topic}</Badge>
              <span className="text-xs text-ds-text">
                {main.manually_set
                  ? `담당자가 직접 정함${main.edited_by ? ` (${main.edited_by})` : ""}`
                  : main.evidence_type === "explicit"
                    ? "질문·설문에서 확인됨"
                    : "직함·참석 행사로 추정"}
              </span>
              {main.requires_review && <Badge tone="warn">담당자 확인 필요</Badge>}
            </div>
            {main.manually_set && main.edit_note && <p className="text-xs text-ds-muted">정한 이유: {main.edit_note}</p>}
          </div>

          {others.length > 0 && (
            <div className="flex flex-col gap-1.5">
              <p className="text-xs text-ds-muted">그 밖의 관심사</p>
              <div className="flex flex-wrap gap-2">
                {others.map((o) => (
                  <Badge key={o.interest_id}>{o.topic}</Badge>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-col gap-1.5 rounded-lg bg-ds-neutral p-3">
            <p className="text-xs font-medium text-ds-text">
              {aiFound ? `AI 가 질문·설문에서 찾은 관심사: ${aiFound.topic}` : "이렇게 판단한 근거"}
            </p>
            {shown.evidence.length ? (
              <ul className="flex flex-col gap-1.5">
                {shown.evidence.slice(0, 4).map((e) => (
                  <li key={e.record_id} className="text-xs leading-normal text-ds-text">
                    <span className="mr-1.5 text-ds-muted">{eventNames[e.event_id] ?? e.event_id} {e.kind === "question" ? "사전 질문" : "설문"}</span>
                    <q className="text-ds-strong">{e.quote}</q>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-ds-text">
                남긴 질문이나 설문 답이 없어, {shown.inferred_basis.length ? `${shown.inferred_basis.join(" · ")} 을(를) 보고 추정했습니다.` : "근거 기록이 없습니다."}
              </p>
            )}
            <p className="text-xs text-ds-muted">
              질문 {shown.question_record_count}건 · 설문 {shown.survey_count}건 · 서로 다른 행사 {shown.distinct_question_events}곳
              {shown.repeated_records ? " (반복해서 물음)" : ""}
            </p>
          </div>
          {[...new Set([...main.review_reasons, ...(profile.review_reasons ?? [])])]
            .filter((r) => !/답변이 필요한 질문/.test(r)) // 질문은 참가자 요약의 질문 줄에서 처리합니다
            .map((r) => (
              <p key={r} className="text-xs text-ds-warn-600">• {named(r, eventNames)}</p>
            ))}
        </>
      )}

      {editing && target && (
        <div className="grid grid-cols-[1fr_1fr_auto_auto] gap-2 border-t border-ds-line pt-3">
          {records.length > 1 && (
            <select
              aria-label="수정할 행사"
              value={target.event_id}
              onChange={(e) => {
                setTargetEvent(e.target.value);
                setTopic(records.find((r) => r.event_id === e.target.value)?.primary_topic ?? "");
              }}
              className="col-span-full h-8 min-w-0 rounded-lg border border-ds-line px-2 text-[13px]"
            >
              {records.map((r) => (
                <option key={r.event_id} value={r.event_id}>
                  {eventNames[r.event_id] ?? r.event_id} · 현재 {r.primary_topic}
                  {r.needs_review ? " (확인 필요)" : ""}
                </option>
              ))}
            </select>
          )}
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
      {editing && target && <p className="text-xs text-ds-muted">{eventNames[target.event_id] ?? target.event_id} 분석 결과를 수정합니다. 수정 이력이 남습니다.</p>}
      {msg && <p role="alert" className="rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">{msg}</p>}
      <p className="text-xs text-ds-muted">판단 순서: 사전 질문 → 설문 → 직함 → 참석 행사</p>
    </section>
  );
}
