import type { Judgement, TopicRow } from '../../lib/aggregate';
import { UNCLASSIFIED } from '../../lib/aggregate';

const CHIP_CLASSES = ['blue', 'warn', 'violet', 'teal'] as const;

export function topicChipClass(topic: string, index: number): string {
  return topic === UNCLASSIFIED ? 'gray' : CHIP_CLASSES[index % CHIP_CLASSES.length];
}

const JUDGE: Record<Judgement, { label: string; cls: string }> = {
  confirmed: { label: '확정', cls: 'green' },
  estimated: { label: '추정', cls: 'warn' },
  needs_check: { label: '확인 필요', cls: 'gray' },
};

interface Props {
  rows: TopicRow[];
  selected: string | null;
  onSelect: (topic: string) => void;
  onReview: (topic: string) => void;
}

export function InterestTable({ rows, selected, onSelect, onReview }: Props) {
  if (!rows.length) return <div className="card empty">이 행사에는 아직 분석된 관심사가 없습니다. “분석 다시 실행”을 눌러 주세요.</div>;
  return (
    <div className="card table" role="table" aria-label="관심사 추출 결과">
      <div className="tr head" role="row">
        <span role="columnheader">관심사</span>
        <span role="columnheader">대상</span>
        <span role="columnheader">주요 근거</span>
        <span role="columnheader">판단</span>
      </div>
      {rows.map((r, i) => {
        const sel = r.topic === selected;
        const j = JUDGE[r.judgement];
        return (
          <div key={r.topic} role="row" className={`tr${sel ? ' sel' : ''}`} onClick={() => onSelect(r.topic)} style={{ cursor: 'pointer' }}>
            <span role="cell">
              {sel ? <span className="topic-name" style={{ fontSize: 12, paddingLeft: 10 }}>{r.topic}</span>
                : <span className={`pill ${topicChipClass(r.topic, i)}`}>{r.topic}</span>}
            </span>
            <span role="cell">{r.count}</span>
            <span role="cell" className="basis">{r.basis}</span>
            <span role="cell" className="judge">
              <span className={`pill ${j.cls}`}>{j.label}</span>
              {r.reviewCount > 0 && (
                <button
                  type="button"
                  className="pill warn btn-pill"
                  onClick={(e) => { e.stopPropagation(); onReview(r.topic); }}
                  title="담당자 확인이 필요한 항목 보기"
                >
                  확인 {r.reviewCount}
                </button>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}
