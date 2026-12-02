import { Chip, type ChipTone } from "@/components/chip";
import { policyChecks, policyCount, type CheckState } from "@/lib/b/drafts";
import { fmtSchedule } from "@/lib/b/drafts";
import { KIND_LABEL } from "@/lib/b/drafts";
import type { ContactHistory, Draft, DraftPreview, InterestRecord } from "@/lib/b/types";

const BADGE: Record<CheckState, { label: string; tone: ChipTone }> = {
  pass: { label: "통과", tone: "brand" },
  check: { label: "확인", tone: "warn" },
  fail: { label: "실패", tone: "danger" },
};

export function PolicyCheckCard({ draft }: { draft: Draft | null }) {
  const checks = policyChecks(draft?.policy ?? null);
  const n = policyCount(draft?.policy ?? null);
  return (
    <section aria-label="정책 검사" className="rounded-xl border border-ds-line bg-ds-surface p-5">
      <div className="mb-3.5 flex items-center justify-between">
        <h3 className="text-base font-bold text-ds-strong">정책 검사</h3>
        {checks.length > 0 && (n > 0 ? <Chip tone="warn">{n}건</Chip> : <Chip tone="brand">통과</Chip>)}
      </div>
      {checks.length === 0 ? (
        <p className="text-xs text-ds-muted">검사 결과가 없습니다.</p>
      ) : (
        <ul className="grid gap-3.5">
          {checks.map((c) => (
            <li key={c.label} title={c.note} className="flex items-center gap-2.5 text-xs text-ds-text">
              <Chip tone={BADGE[c.state].tone} className="min-w-10 text-center">{BADGE[c.state].label}</Chip>
              <span>{c.label}</span>
            </li>
          ))}
        </ul>
      )}
      {draft?.policy?.violations
        .filter((v) => v.severity === "error")
        .map((v) => (
          <p key={v.rule + v.message} className="mt-1.5 text-xs text-ds-danger-500">• {v.message}</p>
        ))}
    </section>
  );
}

export function JudgementCard({
  draft,
  preview,
  interest,
}: {
  draft: Draft | null;
  preview: DraftPreview | null;
  interest: InterestRecord | null;
}) {
  const lines: string[] = [];
  if (interest) {
    const q = interest.tags.find((t) => t.source === "pre_question" || t.source === "known_question");
    if (q) lines.push(`질문 “${q.evidence}” → 관심사 ${interest.primary_topic}`);
    if (interest.recommendation.reason) lines.push(`글 추천: ${interest.recommendation.reason}`);
  }
  if (preview?.articles.length)
    lines.push(`참고 글 ${preview.articles.length}편: ${preview.articles.map((a) => `「${a.title}」`).join(", ")}`);
  return (
    <section aria-label="AI 판단 근거" className="rounded-xl border border-ds-line bg-ds-surface p-5">
      <h3 className="mb-2.5 text-base font-bold text-ds-strong">AI 판단 근거</h3>
      {draft?.personalization.length ? (
        <div className="flex flex-wrap gap-2">
          {draft.personalization.map((p) => (
            <Chip key={p}>{p}</Chip>
          ))}
        </div>
      ) : null}
      {lines.length > 0 ? (
        <ul className="mt-2 grid gap-1.5 text-xs leading-normal text-ds-text">
          {lines.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      ) : (
        <p className="text-xs leading-[18px] text-ds-muted">
          질문 우선 답변 → 관련 글 1편 → 다음 할 일 순으로 구성합니다. 근거 없는 가격 정보는 생성하지 않습니다.
        </p>
      )}
    </section>
  );
}

/** FR-075 연락 이력: 보낸·준비한 메일, 남긴 질문과 답변, 반복 연락 제한 */
export function HistoryCard({ history }: { history: ContactHistory | null }) {
  return (
    <section aria-label="연락 이력" className="rounded-xl border border-ds-line bg-ds-surface p-5">
      <div className="mb-2.5 flex items-center justify-between">
        <h3 className="text-base font-bold text-ds-strong">연락 이력</h3>
        {history?.repeat_blocked && <Chip tone="danger">반복 연락 제한</Chip>}
      </div>
      {!history ? (
        <p className="text-xs text-ds-muted">불러오는 중…</p>
      ) : (
        <div className="grid gap-2.5 text-xs text-ds-text">
          {history.repeat_reason && <p className="text-ds-danger-500">{history.repeat_reason}</p>}
          <p className="text-ds-muted">
            개별 연락 발송 {history.individual_contacts_sent}건
            {history.reply_tracking ? "" : " · 회신 기록은 아직 연결되지 않음(회신 없음으로 봄)"}
          </p>
          {history.mails.length === 0 ? (
            <p className="text-ds-muted">준비된 메일이 없습니다.</p>
          ) : (
            <ul className="grid gap-1.5">
              {history.mails.map((m) => (
                <li key={m.draft_id} className="flex flex-wrap items-center gap-1.5">
                  <Chip tone={m.sent_at ? "teal" : "neutral"}>{KIND_LABEL[m.kind]}</Chip>
                  <span>{m.event_id ?? m.issue_date}</span>
                  <span className="text-ds-muted">
                    {m.sent_at ? `보냄(가상) ${fmtSchedule(m.sent_at)}` : m.scheduled_send_at ? `예정 ${fmtSchedule(m.scheduled_send_at)}` : m.status}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {history.deliveries && history.deliveries.length > 0 && (
            <div>
              <p className="mb-1 text-ds-muted">전달한 글 {history.deliveries.length}편</p>
              <ul className="grid gap-1">
                {history.deliveries.map((d) => (
                  <li key={`${d.article_id}-${d.kind}-${d.event_id ?? d.issue_date}`} className="flex flex-wrap items-center gap-1.5">
                    <Chip tone={d.sent ? "teal" : "neutral"}>{d.sent ? "보냄(가상)" : "예정"}</Chip>
                    <span>「{d.title ?? d.article_id}」</span>
                    <span className="text-ds-muted">{KIND_LABEL[d.kind]} · {d.event_id ?? d.issue_date}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {history.questions.map((q) => (
            <p key={q.event_id + q.question} className="leading-normal">
              질문({q.event_id}) “{q.question}”
              <br />
              <span className="text-ds-muted">
                {q.answer ? `답변 승인됨${q.answered_in_field_by ? ` · 현장 답변 ${q.answered_in_field_by}` : ""}` : "답변 기록 없음"}
              </span>
            </p>
          ))}
        </div>
      )}
    </section>
  );
}
