import type { Draft, DraftPreview, InterestRecord } from '../../api/types';
import { policyChecks, policyCount, type CheckState } from '../../lib/drafts';

const BADGE: Record<CheckState, { label: string; cls: string }> = {
  pass: { label: '통과', cls: 'green' }, check: { label: '확인', cls: 'warn' }, fail: { label: '실패', cls: 'red' },
};

export function PolicyCheckCard({ draft }: { draft: Draft | null }) {
  const checks = policyChecks(draft?.policy ?? null);
  const n = policyCount(draft?.policy ?? null);
  return (
    <section className="card pad" aria-label="정책 검사">
      <div className="card-head">
        <h3>정책 검사</h3>
        {checks.length > 0 && (n > 0 ? <span className="pill warn">{n}건</span> : <span className="pill green">통과</span>)}
      </div>
      {checks.length === 0 ? <p className="muted">검사 결과가 없습니다.</p> : (
        <ul className="checks">
          {checks.map((c) => (
            <li key={c.label} title={c.note}>
              <span className={`pill ${BADGE[c.state].cls}`}>{BADGE[c.state].label}</span>
              <span>{c.label}</span>
            </li>
          ))}
        </ul>
      )}
      {draft?.policy?.violations.filter((v) => v.severity === 'error').map((v) => (
        <p key={v.rule + v.message} className="muted err-line">• {v.message}</p>
      ))}
    </section>
  );
}

export function JudgementCard({ draft, preview, interest }: { draft: Draft | null; preview: DraftPreview | null; interest: InterestRecord | null }) {
  const lines: string[] = [];
  if (interest) {
    const q = interest.tags.find((t) => t.source === 'pre_question' || t.source === 'known_question');
    if (q) lines.push(`질문 “${q.evidence}” → 관심사 ${interest.primary_topic}`);
    if (interest.recommendation.reason) lines.push(`글 추천: ${interest.recommendation.reason}`);
  }
  if (preview?.articles.length) lines.push(`참고 글 ${preview.articles.length}편: ${preview.articles.map((a) => `「${a.title}」`).join(', ')}`);
  return (
    <section className="card pad" aria-label="AI 판단 근거">
      <h3 className="card-title">AI 판단 근거</h3>
      {draft?.personalization.length ? (
        <div className="chips" style={{ marginTop: 0 }}>{draft.personalization.map((p) => <span key={p} className="pill gray">{p}</span>)}</div>
      ) : null}
      {lines.length > 0 ? (
        <ul className="why">{lines.map((l) => <li key={l}>{l}</li>)}</ul>
      ) : (
        <p className="muted">질문 우선 답변 → 관련 글 1편 → 다음 할 일 순으로 구성합니다. 근거 없는 가격 정보는 생성하지 않습니다.</p>
      )}
    </section>
  );
}
