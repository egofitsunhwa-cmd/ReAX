import type { Unmet } from '../../api/types';

export function UnmetCard({ unmet, topic }: { unmet: Unmet | null; topic: string | null }) {
  const byTopic = unmet?.['주제별 미충족 질문 수'] ?? [];
  const questions = unmet?.['답하는 글이 없는 질문'] ?? [];
  const noArticleTopics = unmet?.['발행 글이 없는 주제'] ?? [];
  // 선택한 관심사에 미충족 질문이 있으면 그 관심사를, 없으면 가장 많은 관심사를 보여 준다.
  const focus = byTopic.find(([t]) => t === topic) ?? byTopic[0];
  const list = focus ? questions.filter((q) => q.topic === focus[0]).slice(0, 3) : [];

  return (
    <section className="card pad unmet" aria-label="미충족 관심사">
      <div className="card-head">
        <h3>미충족 관심사</h3>
        {(focus || noArticleTopics.length > 0) && <span className="pill warn">기획 필요</span>}
      </div>
      {focus ? (
        <>
          <h4>{focus[0]} 관심 {focus[1]}명 · 질문에 답하는 글 없음</h4>
          <p className="muted">
            관련 글이 없으면 억지로 추천하지 않고 미충족 관심사로 기록합니다. 콘텐츠 기획 인사이트로 대시보드에 반영됩니다.
          </p>
          {list.length > 0 && (
            <ul>
              {list.map((q) => (
                <li key={q.question}><span>{q.question}</span><span>{q.participants}명</span></li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p className="muted">지금은 답하는 글이 없는 질문이 없습니다.</p>
      )}
      {noArticleTopics.length > 0 && <p className="muted" style={{ marginTop: 10 }}>발행 글이 없는 주제: {noArticleTopics.join(', ')}</p>}
    </section>
  );
}
