import type { ArticleRow } from '../../lib/aggregate';
import { mmdd } from '../../lib/aggregate';

export function ContentMatching({ rows }: { rows: ArticleRow[] }) {
  if (!rows.length) return <div className="card empty">이 관심사로 발행된 글이 없습니다. 억지로 추천하지 않고 미충족 관심사로 기록합니다.</div>;
  return (
    <div className="card articles">
      {rows.map(({ article: a, rank, excluded, basis, recommendedCount }) => (
        <div className="art" key={a.article_id}>
          <div>
            <b><a href={a.url} target="_blank" rel="noreferrer">{a.title}</a></b>
            <small>
              {a.channel} · {mmdd(a.published_at)} {excluded ? '예정' : '발행'} ·{' '}
              {excluded ? '발송일 이후' : basis}
              {recommendedCount > 0 ? ` · ${recommendedCount}명에게 추천` : ''}
            </small>
          </div>
          {excluded ? <span className="pill gray" title={a.status_reason ?? undefined}>제외</span>
            : rank ? <span className="pill green">추천 {rank}</span>
            : <span className="pill gray">후보</span>}
        </div>
      ))}
    </div>
  );
}
