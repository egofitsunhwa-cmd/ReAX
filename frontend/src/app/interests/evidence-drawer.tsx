"use client";

import { useState } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";
import type { InterestProfile, InterestRecord, TagSource } from "@/lib/b/types";

import { editInterest, fetchProfile } from "./actions";

const SOURCE_LABEL: Record<TagSource, string> = {
  known_question: "확인된 질문",
  pre_question: "사전 질문",
  survey_q5: "설문 Q5",
  job_title: "직함 추정",
  event_type: "행사 유형 추정",
};
const LIMIT = 30;

export function EvidenceDrawer({
  title,
  records,
  topics,
  canEdit,
  onClose,
  onChanged,
}: {
  title: string;
  records: InterestRecord[];
  topics: string[];
  canEdit: boolean;
  onClose: () => void;
  onChanged: (message: string) => void;
}) {
  return (
    <>
      <div className="fixed inset-0 z-40 bg-ds-strong/35" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="fixed top-0 right-0 bottom-0 z-[41] flex w-[520px] max-w-screen flex-col bg-ds-surface shadow-[-8px_0_24px_rgba(0,0,0,0.12)]"
      >
        <div className="flex items-center justify-between border-b border-ds-line px-5 py-[18px]">
          <h3 className="text-base font-bold text-ds-strong">{title}</h3>
          <button type="button" onClick={onClose} aria-label="닫기" className="text-[22px] leading-none text-ds-muted">
            ×
          </button>
        </div>
        <div className="flex-1 overflow-auto px-5 pt-2 pb-6">
          <p className="mt-2.5 text-xs leading-[18px] text-ds-muted">
            참가자 {records.length}명{records.length > LIMIT ? ` 중 ${LIMIT}명만 표시` : ""} · 판단 근거는 원문 그대로 보여 드립니다. 이름·이메일은 표시하지 않습니다.
          </p>
          {records.slice(0, LIMIT).map((r) => (
            <Person
              key={`${r.participant_id}-${r.event_id}`}
              r={r}
              topics={topics}
              canEdit={canEdit}
              onChanged={onChanged}
            />
          ))}
        </div>
      </aside>
    </>
  );
}

function Person({
  r,
  topics,
  canEdit,
  onChanged,
}: {
  r: InterestRecord;
  topics: string[];
  canEdit: boolean;
  onChanged: (m: string) => void;
}) {
  const [profile, setProfile] = useState<InterestProfile | null>(null);
  const [topic, setTopic] = useState(r.primary_topic);
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const main = profile?.interests[0];

  async function loadProfile() {
    const res = await fetchProfile(r.participant_id);
    if (res.ok) setProfile(res.data);
    else setMsg(res.message);
  }
  async function save() {
    setBusy(true);
    setMsg("");
    const res = await editInterest(r.participant_id, r.event_id, topic, note);
    setBusy(false);
    if (res.ok) onChanged(`관심사를 “${topic}”(으)로 수정했습니다. 수정 이력이 남습니다.`);
    else setMsg(res.message);
  }

  return (
    <div className="border-b border-ds-line py-3.5">
      <div className="flex items-center justify-between gap-2">
        <b className="font-medium">
          참가자 {r.participant_id.slice(0, 8)} · {r.event_id}
        </b>
        <span className="flex flex-wrap items-center gap-1.5">
          <Chip tone="brand">{r.primary_topic}</Chip>
          {r.edited_by && <Chip tone="info">담당자 수정</Chip>}
          {r.needs_review && <Chip tone="warn">담당자 확인 필요</Chip>}
        </span>
      </div>
      <div className="mt-2 grid gap-1.5 text-xs text-ds-text">
        {r.tags.slice(0, 3).map((t, i) => (
          <div key={i}>
            <Chip>{SOURCE_LABEL[t.source]}</Chip> <q className="text-ds-strong">{t.evidence}</q> → {t.topic} · 신뢰도{" "}
            {Math.round(t.confidence * 100)}%{t.inferred ? " (추정)" : ""}
          </div>
        ))}
        <div>
          추천: {r.recommendation.title ? `「${r.recommendation.title}」` : "추천하지 않음"} · {r.recommendation.reason}
        </div>
        {r.review_reasons.map((x) => (
          <div key={x} className="text-ds-warn-600">• {x}</div>
        ))}
      </div>
      {!profile ? (
        <button type="button" className="mt-2 text-xs text-ds-info-500" onClick={() => void loadProfile()}>
          누적 판단 근거 보기
        </button>
      ) : (
        <div className="mt-2 grid gap-1 rounded-lg bg-ds-canvas px-3 py-2.5 text-xs text-ds-text">
          <div>
            핵심 관심사 {main?.interest_id} {main?.topic}
            {main?.manually_set ? " (담당자 지정)" : ""}
          </div>
          <div>
            질문 {main?.question_record_count ?? 0}건 · 설문 {main?.survey_count ?? 0}건 · 서로 다른 행사{" "}
            {main?.distinct_question_events ?? 0}곳{main?.repeated_records ? " (반복)" : ""}
            {main?.span_days ? ` · ${main.span_days}일 간격` : ""}
          </div>
          <div>
            신청 {profile.engagement.registrations}회 · 참석 {profile.engagement.attended}회 · 도입 의향{" "}
            {profile.adoption_intent.status ?? "없음"}
          </div>
          {profile.review_reasons.map((x) => (
            <div key={x} className="text-ds-warn-600">• {x}</div>
          ))}
        </div>
      )}
      {canEdit && (
        <div className="mt-2.5 grid grid-cols-[1fr_1fr_auto] gap-2">
          <select
            aria-label="관심사 수정"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            className="h-8 min-w-0 rounded-lg border border-ds-line px-2 text-[13px]"
          >
            {topics.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
          <input
            aria-label="수정 사유"
            placeholder="수정 사유(선택)"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="h-8 min-w-0 rounded-lg border border-ds-line px-2 text-[13px]"
          />
          <button
            type="button"
            className={`${button.secondary} !h-8 !px-3 !text-[13px]`}
            disabled={busy || topic === r.primary_topic}
            onClick={() => void save()}
          >
            수정
          </button>
        </div>
      )}
      {msg && (
        <div role="alert" className="mt-2.5 rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">
          {msg}
        </div>
      )}
    </div>
  );
}
