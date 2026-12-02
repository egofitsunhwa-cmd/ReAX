import { Chip, type ChipTone } from "@/components/chip";
import { policyChecks, policyCount, type CheckState } from "@/lib/b/drafts";
import type { Draft, DraftPreview, InterestRecord } from "@/lib/b/types";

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
