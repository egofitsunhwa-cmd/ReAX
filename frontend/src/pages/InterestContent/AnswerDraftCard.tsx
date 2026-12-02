import { useEffect, useState } from 'react';
import { api } from '../../api/endpoints';
import type { Answer } from '../../api/types';
import { useRole } from '../../context/RoleContext';
import { approvedAnswerFor, draftAnswerText, type QuestionGroup } from '../../lib/aggregate';
import { errorText } from './useInterestData';

interface Props {
  groups: QuestionGroup[];
  answers: Answer[];
  eventId: string;
  onEvidence: (g: QuestionGroup) => void;
  onApplied: (message: string) => void;
}

export function AnswerDraftCard({ groups, answers, eventId, onEvidence, onApplied }: Props) {
  const { role, canEdit } = useRole();
  const [index, setIndex] = useState(0);
  const group = groups[Math.min(index, groups.length - 1)];
  const approved = group ? approvedAnswerFor(group, answers) : null;
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => { setIndex(0); }, [groups.length, eventId]);
  useEffect(() => {
    if (group) setText(approved?.answer_text ?? draftAnswerText(group));
    setError('');
  }, [group?.norm, approved?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!group) {
    return (
      <section className="card pad" aria-label="질문 답변 초안">
        <div className="card-head"><h3>질문 답변 초안 (근거 기반)</h3></div>
        <p className="muted">이 관심사에는 답변이 필요한 참가자 질문이 없습니다.</p>
      </section>
    );
  }

  async function apply() {
    setBusy(true);
    setError('');
    try {
      const a = await api.createAnswer(role, {
        question: group.question, answer_text: text, topic: group.records[0].primary_topic,
        article_id: group.article?.id ?? null, event_id: eventId,
      });
      if (role === 'head') {
        const r = await api.approveAnswer(role, a.id);
        onApplied(`승인 완료 · 메일 초안 ${r.refreshed_drafts}건 갱신, 담당자 확인 ${r.resolved_interests}건 해소`);
      } else {
        onApplied('답변을 등록했습니다. 본부장 승인 후 같은 질문의 메일 초안에 반영됩니다.');
      }
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card pad" aria-label="질문 답변 초안">
      <div className="card-head">
        <h3>질문 답변 초안 (근거 기반)</h3>
        {approved ? <span className="pill blue">답변 모음 재사용</span>
          : group.needsAnswer ? <span className="pill warn">담당자 답변 필요</span> : null}
      </div>
      {groups.length > 1 && (
        <div className="pager" style={{ marginBottom: 4 }}>
          <button type="button" aria-label="이전 질문" disabled={index === 0} onClick={() => setIndex(index - 1)}>‹</button>
          질문 {index + 1} / {groups.length} · 같은 질문 {group.records.length}명
          <button type="button" aria-label="다음 질문" disabled={index >= groups.length - 1} onClick={() => setIndex(index + 1)}>›</button>
        </div>
      )}
      <label className="l">참가자 질문</label>
      <div className="qbox">“{group.question}”</div>
      <label className="l" htmlFor="answer-draft">답변 초안</label>
      <textarea id="answer-draft" className="draft" value={text} onChange={(e) => setText(e.target.value)} readOnly={!canEdit} />
      <div className="chips">
        {approved ? <span className="pill green">근거: 승인된 답변</span>
          : group.article ? <span className="pill green">근거: 발행 글 1</span> : null}
        {group.needsAnswer && !approved && (
          <span className="pill warn">{group.article ? '질문에 직접 답하는지 확인 → 담당자 확인' : '관련 발행 글 없음 → 담당자 확인'}</span>
        )}
      </div>
      {error && <div className="notice err" role="alert">{error}</div>}
      {!canEdit && <div className="notice">영업팀장 권한으로는 답변을 등록할 수 없습니다.</div>}
      <div className="btn-row">
        <button type="button" className="btn lg" onClick={() => onEvidence(group)}>근거 보기</button>
        <button type="button" className="btn primary lg" onClick={() => void apply()} disabled={!canEdit || busy || !text.trim()}>
          {busy ? '반영 중…' : '초안에 반영'}
        </button>
      </div>
    </section>
  );
}
