"use client";

import Link from "next/link";
import { useState } from "react";

import { Chip } from "@/components/chip";
import { interestReviewReasons, normalizeText, reviewGroups, type ReviewGroup } from "@/lib/b/aggregate";
import type { InterestProfile, InterestRecord, TagSource } from "@/lib/b/types";

import { fetchProfile } from "./actions";

const SOURCE_LABEL: Record<TagSource, string> = {
  known_question: "확인된 질문",
  pre_question: "사전 질문",
  survey_q5: "설문 Q5",
  job_title: "직함 추정",
  event_type: "행사 유형 추정",
};
export function EvidenceDrawer({
  title,
  records,
  names,
  eventNames,
  canEdit,
  onClose,
}: {
  title: string;
  records: InterestRecord[];
  /** 참가자 아이디 → 이름 (이메일은 받지 않는다) */
  names: Record<string, string>;
  eventNames: Record<string, string>;
  canEdit: boolean;
  onClose: () => void;
}) {
  const groups = reviewGroups(records);
  const questions = groups.filter((g) => g.question).length;
  return (
    <>
      <div className="fixed inset-0 z-40 bg-ds-strong/35" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="fixed top-0 right-0 bottom-0 z-[41] flex w-[560px] max-w-screen flex-col bg-ds-surface shadow-[-8px_0_24px_rgba(0,0,0,0.12)]"
      >
        <div className="flex items-center justify-between border-b border-ds-line px-5 py-[18px]">
          <h3 className="text-base font-bold text-ds-strong">{title}</h3>
          <button type="button" onClick={onClose} aria-label="닫기" className="text-[22px] leading-none text-ds-muted">
            ×
          </button>
        </div>
        <div className="flex-1 overflow-auto px-5 pt-3 pb-6">
          {records.length === 0 ? (
            <p className="text-[13px] text-ds-muted">확인이 필요한 항목이 없습니다.</p>
          ) : (
            <p className="rounded-lg bg-ds-neutral px-3.5 py-3 text-[13px] leading-5 text-ds-strong">
              <b>참가 {records.length}건</b>이 확인을 기다립니다.
              {questions > 0 && ` 같은 질문 문장을 남긴 사람끼리 묶어서, 살펴볼 내용은 ${groups.length}가지입니다.`}
            </p>
          )}
          {groups.map((g) => (
            <Group key={g.key} g={g} names={names} eventNames={eventNames} canEdit={canEdit} />
          ))}
        </div>
      </aside>
    </>
  );
}

function Group({
  g,
  names,
  eventNames,
  canEdit,
}: {
  g: ReviewGroup;
  names: Record<string, string>;
  eventNames: Record<string, string>;
  canEdit: boolean;
}) {
  const [open, setOpen] = useState(false);
  const who = g.records.map((r) => names[r.participant_id] ?? "이름 없음");
  const named = (text: string) => text.replace(/\bE\d{2}\b/g, (c) => eventNames[c] ?? c);
  return (
    <section aria-label={g.question ?? g.why} className="mt-3 rounded-xl border border-ds-line p-3.5">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-medium text-ds-strong">{g.question ? `“${g.question}”` : "질문 없음"}</p>
        <Chip tone="warn">{g.records.length}명</Chip>
      </div>
      <p className="mt-1.5 text-xs leading-[18px] text-ds-warn-600">{named(g.why)}</p>
            <p className="mt-1.5 text-xs leading-[18px] text-ds-text">
        {who.slice(0, 6).join(", ")}
        {who.length > 6 ? ` 외 ${who.length - 6}명` : ""}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-4 text-xs font-medium">
        <button type="button" aria-expanded={open} className="text-ds-info-500" onClick={() => setOpen(!open)}>
          {open ? "사람별 근거 접기" : "사람별 근거 보기"}
        </button>
      </div>
      {open && (
        <div className="mt-1">
          {g.records.map((r) => (
            <Person
              key={`${r.participant_id}-${r.event_id}`}
              r={r}
              name={names[r.participant_id] ?? "이름 없음"}
              eventName={eventNames[r.event_id] ?? r.event_id}
              named={named}
              group={g}
              canEdit={canEdit}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function Person({
  r,
  name,
  eventName,
  named,
  group,
  canEdit,
}: {
  r: InterestRecord;
  name: string;
  eventName: string;
  named: (text: string) => string;
  /** 이 사람이 속한 묶음. 묶음 위에 이미 적은 질문·사유는 되풀이하지 않는다 */
  group: ReviewGroup;
  canEdit: boolean;
}) {
  const [profile, setProfile] = useState<InterestProfile | null>(null);
  const [msg, setMsg] = useState("");
  const main = profile?.interests[0];
  const shared = group.question ? normalizeText(group.question) : null;
  const tags = r.tags.filter((t) => normalizeText(t.evidence) !== shared).slice(0, 3); // 이 사람에게만 있는 근거
  const reasons = interestReviewReasons(r).slice(1); // 첫 사유는 묶음 위에 적었다

  async function loadProfile() {
    const res = await fetchProfile(r.participant_id);
    if (res.ok) setProfile(res.data);
    else setMsg(res.message);
  }
  return (
    <div className="border-b border-ds-line py-3.5">
      <div className="flex items-center justify-between gap-2">
        <span className="min-w-0 text-[13px]">
          <Link href={`/participants/${r.participant_id}`} className="font-medium text-ds-strong hover:underline">
            {name}
          </Link>
          <span className="ml-1.5 text-xs text-ds-muted">{eventName}</span>
        </span>
        <span className="flex flex-wrap items-center gap-1.5">
          <Chip tone="brand">{r.primary_topic}</Chip>
          {r.edited_by && <Chip tone="info">담당자 수정</Chip>}
        </span>
      </div>
      {(tags.length > 0 || reasons.length > 0) && (
        <div className="mt-2 grid gap-1.5 text-xs text-ds-text">
          {tags.map((t, i) => (
            <div key={i}>
              <Chip>{SOURCE_LABEL[t.source]}</Chip> <q className="text-ds-strong">{t.evidence}</q> → {t.topic} · 신뢰도{" "}
              {Math.round(t.confidence * 100)}%{t.inferred ? " (추정)" : ""}
            </div>
          ))}
          {reasons.map((x) => (
            <div key={x} className="text-ds-warn-600">• {named(x)}</div>
          ))}
        </div>
      )}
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
            <div key={x} className="text-ds-warn-600">• {named(x)}</div>
          ))}
        </div>
      )}
      <Link href={`/participants/${r.participant_id}`} className="mt-2 ml-4 inline-block text-xs font-medium text-ds-brand-600 hover:underline">
        {canEdit ? "참가자 상세에서 관심사 수정" : "참가자 상세 보기"}
      </Link>
      {msg && (
        <div role="alert" className="mt-2.5 rounded-lg bg-ds-danger-50 px-3 py-2 text-xs text-red-700">
          {msg}
        </div>
      )}
    </div>
  );
}
