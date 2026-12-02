import type { Answer, Article, InterestRecord, Tag } from '../api/types';

export const UNCLASSIFIED = '분류 불가';
const QUESTION_SOURCES = new Set(['pre_question', 'known_question']);

/** 백엔드 normalize_text 와 같은 규칙 (같은 질문을 같은 키로 묶는다). */
export function normalizeText(s: string): string {
  return (s || '').replace(/[^\p{L}\p{N}_\s]/gu, ' ').replace(/\s+/g, ' ').trim().toLowerCase();
}

export function primaryTag(r: InterestRecord): Tag | undefined {
  return r.tags.find((t) => t.topic === r.primary_topic) ?? r.tags[0];
}

export function questionOf(r: InterestRecord): string | null {
  return r.tags.find((t) => QUESTION_SOURCES.has(t.source))?.evidence ?? null;
}

// ---- 관심사 추출 결과 표 -------------------------------------------------------------------------------------
export type Judgement = 'confirmed' | 'estimated' | 'needs_check';

export interface TopicRow {
  topic: string;
  count: number;
  byQuestion: number;
  bySurvey: number;
  byInference: number;
  reviewCount: number; // 담당자 확인이 필요한 항목 수 (needs_review)
  judgement: Judgement;
  basis: string;
}

function basisText(row: Pick<TopicRow, 'topic' | 'byQuestion' | 'bySurvey' | 'byInference'>): string {
  if (row.topic === UNCLASSIFIED) return '근거 부족 → 담당자 확인';
  const parts: string[] = [];
  if (row.byQuestion) parts.push(`사전 질문 ${row.byQuestion}`);
  if (row.bySurvey) parts.push(`설문 ${row.bySurvey}`);
  if (row.byInference) parts.push(parts.length ? `직함·행사 유형 추론 ${row.byInference}` : '직함·행사 유형 추론');
  return parts.join(' · ');
}

/** 대표 관심사별로 묶는다. 한 사람은 대표 관심사의 근거 하나(사전 질문 > 설문 > 추론)로만 센다 (FR-040). */
export function summarizeTopics(records: InterestRecord[]): TopicRow[] {
  const by = new Map<string, InterestRecord[]>();
  for (const r of records) by.set(r.primary_topic, [...(by.get(r.primary_topic) ?? []), r]);
  const rows: TopicRow[] = [];
  for (const [topic, rs] of by) {
    let byQuestion = 0, bySurvey = 0, byInference = 0, inferred = 0;
    for (const r of rs) {
      const t = primaryTag(r);
      if (t && QUESTION_SOURCES.has(t.source)) byQuestion++;
      else if (t?.source === 'survey_q5') bySurvey++;
      else byInference++;
      if (t?.inferred) inferred++;
    }
    const judgement: Judgement = topic === UNCLASSIFIED ? 'needs_check' : inferred * 2 > rs.length ? 'estimated' : 'confirmed';
    const row = { topic, count: rs.length, byQuestion, bySurvey, byInference, reviewCount: rs.filter((r) => r.needs_review).length };
    rows.push({ ...row, judgement, basis: basisText(row) });
  }
  return rows.sort((a, b) => (a.topic === UNCLASSIFIED ? 1 : b.topic === UNCLASSIFIED ? -1 : b.count - a.count));
}

// ---- 콘텐츠 매칭 --------------------------------------------------------------------------------------------
export interface ArticleRow {
  article: Article;
  recommendedCount: number;
  rank: number | null; // 추천 순위 (추천된 글만)
  excluded: boolean; // 발송일 이후 등 확인 필요한 글 (FR-194)
  basis: string;
}

export function articleRows(topic: string, records: InterestRecord[], articles: Article[], limit = 6): ArticleRow[] {
  const recs = records.filter((r) => r.primary_topic === topic && r.recommendation.article_id);
  const count = new Map<string, number>();
  const reasons = new Map<string, string[]>();
  for (const r of recs) {
    const id = r.recommendation.article_id as string;
    count.set(id, (count.get(id) ?? 0) + 1);
    reasons.set(id, [...(reasons.get(id) ?? []), r.recommendation.reason]);
  }
  const rows = articles
    .filter((a) => a.topic === topic)
    .map<ArticleRow>((a) => {
      const rs = reasons.get(a.article_id) ?? [];
      const basis = ['관심사', ...(rs.some((x) => x.includes('유사도')) ? ['질문'] : []), ...(rs.some((x) => x.includes('대상 독자')) ? ['대상 독자'] : [])];
      return {
        article: a,
        recommendedCount: count.get(a.article_id) ?? 0,
        rank: null,
        excluded: a.status !== 'active',
        basis: `${basis.join('·')} 일치`,
      };
    });
  const ranked = rows.filter((r) => !r.excluded && r.recommendedCount > 0).sort((a, b) => b.recommendedCount - a.recommendedCount);
  ranked.forEach((r, i) => (r.rank = i + 1));
  const candidates = rows.filter((r) => !r.excluded && r.recommendedCount === 0).sort((a, b) => b.article.published_at.localeCompare(a.article.published_at));
  const excluded = rows.filter((r) => r.excluded).sort((a, b) => a.article.published_at.localeCompare(b.article.published_at));
  return [...ranked, ...candidates, ...excluded].slice(0, limit);
}

export function mmdd(date: string): string {
  const [, m, d] = date.split('-');
  return `${m}.${d}`;
}

// ---- 질문 묶음 · 답변 초안 -------------------------------------------------------------------------------------
export interface QuestionGroup {
  question: string;
  norm: string;
  records: InterestRecord[];
  needsAnswer: boolean;
  article: { id: string; title: string; url: string | null } | null;
}

/** 같은 질문끼리 묶는다. 담당자 답변이 필요한 질문을 앞에, 같으면 많이 물은 질문을 앞에 둔다. */
export function questionGroups(records: InterestRecord[]): QuestionGroup[] {
  const by = new Map<string, QuestionGroup>();
  for (const r of records) {
    const q = questionOf(r);
    if (!q || r.recommendation.answer_status === '질문 없음') continue;
    const norm = normalizeText(q);
    const g = by.get(norm) ?? { question: q, norm, records: [], needsAnswer: false, article: null };
    g.records.push(r);
    g.needsAnswer ||= r.recommendation.answer_status === '담당자 답변 필요';
    if (!g.article && r.recommendation.article_id && r.recommendation.title) {
      g.article = { id: r.recommendation.article_id, title: r.recommendation.title, url: r.recommendation.url };
    }
    by.set(norm, g);
  }
  return [...by.values()].sort((a, b) => Number(b.needsAnswer) - Number(a.needsAnswer) || b.records.length - a.records.length);
}

export function approvedAnswerFor(group: QuestionGroup, answers: Answer[]): Answer | null {
  return answers.filter((a) => a.status === 'approved').find((a) => normalizeText(a.question) === group.norm) ?? null;
}

/** 답변 초안의 시작 문장. 발행 글이 있으면 그 제목을 가리키고, 사실(가격·기간 등)은 만들어 내지 않는다. */
export function draftAnswerText(group: QuestionGroup): string {
  if (group.article) {
    return `문의 주신 내용은 「${group.article.title}」에 정리되어 있습니다. 정확한 내용은 담당자가 별도로 안내드리겠습니다.`;
  }
  return '문의 주신 내용은 담당자가 확인한 뒤 별도로 안내드리겠습니다.';
}
