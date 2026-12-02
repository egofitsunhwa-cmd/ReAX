import { describe, expect, it } from 'vitest';
import type { Answer, Article, InterestRecord, Tag } from '../api/types';
import {
  UNCLASSIFIED, approvedAnswerFor, articleRows, draftAnswerText, normalizeText, questionGroups, summarizeTopics,
} from './aggregate';

const tag = (topic: string, source: Tag['source'], evidence = '', inferred = false): Tag => ({ topic, source, evidence, confidence: 0.9, inferred });

function rec(id: string, topic: string, tags: Tag[], over: Partial<InterestRecord> = {}): InterestRecord {
  return {
    participant_id: id, event_id: 'E01', primary_topic: topic, tags,
    adoption: { level: 'none', evidence: [], reasons: [] },
    recommendation: { article_id: null, title: null, url: null, topic, reason: '', score: 0, answer_status: '질문 없음' },
    engine: 'rules', needs_review: false, review_reasons: [], new_topic_suggestion: null, edited_by: null, ...over,
  };
}
const withRec = (r: InterestRecord, article_id: string, title: string, reason: string, status: InterestRecord['recommendation']['answer_status']) =>
  ({ ...r, recommendation: { ...r.recommendation, article_id, title, reason, answer_status: status } });

describe('summarizeTopics', () => {
  it('대표 관심사별로 세고 근거 출처를 질문·설문·추론으로 나눈다 (한 사람은 하나만)', () => {
    const rows = summarizeTopics([
      rec('1', 'AI 교육', [tag('AI 교육', 'pre_question', 'q')]),
      rec('2', 'AI 교육', [tag('AI 교육', 'known_question', 'q')]),
      rec('3', 'AI 교육', [tag('AI 교육', 'survey_q5', 'AI 교육')]),
      rec('4', '보안', [tag('보안', 'job_title', 'x', true)]),
      rec('5', UNCLASSIFIED, [], { needs_review: true }),
    ]);
    expect(rows.map((r) => r.topic)).toEqual(['AI 교육', '보안', UNCLASSIFIED]);          // 많은 순, 분류 불가는 마지막
    expect(rows[0]).toMatchObject({ count: 3, byQuestion: 2, bySurvey: 1, judgement: 'confirmed', basis: '사전 질문 2 · 설문 1' });
    expect(rows[1]).toMatchObject({ judgement: 'estimated', basis: '직함·행사 유형 추론' });
    expect(rows[2]).toMatchObject({ judgement: 'needs_check', basis: '근거 부족 → 담당자 확인', reviewCount: 1 });
  });

  it('담당자 확인이 필요한 항목 수를 행마다 남긴다', () => {
    const rows = summarizeTopics([
      rec('1', 'A', [tag('A', 'pre_question')], { needs_review: true }),
      rec('2', 'A', [tag('A', 'pre_question')]),
    ]);
    expect(rows[0].reviewCount).toBe(1);
  });
});

describe('articleRows', () => {
  const art = (id: string, topic: string, date: string, status: Article['status'] = 'active'): Article => ({
    article_id: id, topic, published_at: date, channel: '블로그', title: id, audience: '경영진', url: '', status, status_reason: null,
  });
  it('추천된 글을 순위대로, 발송일 이후 글은 제외로 맨 뒤에 둔다', () => {
    const records = [
      withRec(rec('1', 'T', []), 'A2', 'A2', '관심사 일치 · 질문과 제목 유사도 0.5', '글로 안내 가능'),
      withRec(rec('2', 'T', []), 'A2', 'A2', '관심사 일치 · 대상 독자 일치', '글로 안내 가능'),
      withRec(rec('3', 'T', []), 'A1', 'A1', '관심사 일치', '담당자 답변 필요'),
    ];
    const rows = articleRows('T', records, [art('A1', 'T', '2026-09-01'), art('A2', 'T', '2026-09-02'), art('A3', 'T', '2026-12-05', 'needs_check'), art('A4', 'T', '2026-09-20'), art('X', 'OTHER', '2026-09-01')]);
    expect(rows.map((r) => [r.article.article_id, r.rank, r.excluded])).toEqual([['A2', 1, false], ['A1', 2, false], ['A4', null, false], ['A3', null, true]]);
    expect(rows[0].basis).toBe('관심사·질문·대상 독자 일치');
  });
});

describe('questionGroups', () => {
  it('같은 질문(띄어쓰기·문장부호 무시)을 묶고 담당자 답변 필요를 앞에 둔다', () => {
    const q1 = (id: string, q: string) => withRec(rec(id, 'T', [tag('T', 'pre_question', q)]), 'A1', '글 1', 'r', '글로 안내 가능');
    const q2 = (id: string, q: string) => withRec(rec(id, 'T', [tag('T', 'pre_question', q)]), 'A2', '글 2', 'r', '담당자 답변 필요');
    const groups = questionGroups([q1('1', '예산은 얼마인가요?'), q1('2', '예산은  얼마인가요'), q2('3', '기간은 얼마나 걸리나요?'), rec('4', 'T', [tag('T', 'job_title', 'x')])]);
    expect(groups.map((g) => [g.question, g.records.length, g.needsAnswer])).toEqual([['기간은 얼마나 걸리나요?', 1, true], ['예산은 얼마인가요?', 2, false]]);
    expect(groups[0].article?.title).toBe('글 2');
  });

  it('승인된 답변이 있으면 그것을 찾고, 없으면 사실을 만들지 않는 초안을 준다', () => {
    const g = questionGroups([withRec(rec('1', 'T', [tag('T', 'pre_question', '비용은 어느 정도인가요?')]), 'A1', '체크리스트', 'r', '담당자 답변 필요')])[0];
    const ans = (status: Answer['status']): Answer => ({ id: 1, question: '비용은 어느 정도인가요', answer_text: '답', topic: null, article_id: null, field_answer_by: null, event_id: null, author: 'a', author_role: 'ops', status, approved_by: null });
    expect(approvedAnswerFor(g, [ans('draft')])).toBeNull();
    expect(approvedAnswerFor(g, [ans('approved')])?.answer_text).toBe('답');
    expect(draftAnswerText(g)).toContain('「체크리스트」');
    expect(draftAnswerText(g)).not.toMatch(/\d+원|\d+일/);                                    // 가격·기간을 지어내지 않는다
    expect(normalizeText('  A,  b?!')).toBe('a b');
  });
});
