import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../../App';

const tag = (topic: string, source: string, evidence: string, inferred = false) => ({ topic, source, evidence, confidence: 0.9, inferred });
const rec = (id: string, topic: string, tags: unknown[], over: Record<string, unknown> = {}, status = '질문 없음', article: string | null = null) => ({
  participant_id: id, event_id: 'E01', primary_topic: topic, tags,
  adoption: { level: 'none', evidence: [], reasons: [] },
  recommendation: { article_id: article, title: article ? '사내 AI 교육 도입 체크리스트' : null, url: null, topic, reason: article ? '관심사 일치 · 질문과 제목 유사도 0.50' : '', score: 0, answer_status: status },
  engine: 'rules', needs_review: false, review_reasons: [], new_topic_suggestion: null, edited_by: null, ...over,
});

const RECORDS = [
  rec('p1', 'AI 교육', [tag('AI 교육', 'pre_question', '교육 비용은 어느 정도인가요?')], { needs_review: true, review_reasons: ['담당자 답변 필요: 확인'] }, '담당자 답변 필요', 'A1'),
  rec('p2', 'AI 교육', [tag('AI 교육', 'survey_q5', 'AI 교육')]),
  rec('p3', '보안', [tag('보안', 'job_title', '대표 → 경영진', true)]),
];
const ARTICLES = [
  { article_id: 'A1', published_at: '2026-09-10', channel: '블로그', title: '사내 AI 교육 도입 체크리스트', topic: 'AI 교육', audience: '경영진', url: 'https://x', status: 'active', status_reason: null },
  { article_id: 'A2', published_at: '2026-12-05', channel: '블로그', title: 'AI 교육 ROI 측정법', topic: 'AI 교육', audience: 'HR', url: 'https://y', status: 'needs_check', status_reason: '미래' },
];

function mockApi(role: () => string) {
  const route = (url: string, method: string): { status: number; body: unknown } => {
    if (url.startsWith('/api/interests/unmet')) return { status: 200, body: { '답하는 글이 없는 질문': [{ question: '교육 비용은 어느 정도인가요?', topic: 'AI 교육', participants: 1, events: ['E01'], related_article: null, reason: null }], '주제별 미충족 질문 수': [['AI 교육', 1]], '추천 글 없는 관심사': [], '발행 글이 없는 주제': [], '새 주제 제안': [] } };
    if (url === '/api/interests') return role() === 'sales' ? { status: 403, body: { detail: '영업팀장 권한으로는 사용할 수 없습니다' } } : { status: 200, body: RECORDS };
    if (url.startsWith('/api/events/E01/attendees')) return { status: 200, body: [{ participant_id: 'p1' }, { participant_id: 'p2' }, { participant_id: 'p3' }] };
    if (url.startsWith('/api/events/E01')) return { status: 200, body: { event_id: 'E01', name: '테스트 세미나', event_type: 't', event_date: '2026-07-09', applications: 3, attended: 3, absent: 0, unknown: 0 } };
    if (url.startsWith('/api/content/articles')) return { status: 200, body: ARTICLES };
    if (url.startsWith('/api/interest-profiles/pending')) return { status: 200, body: [] };
    if (url.startsWith('/api/answers') && method === 'GET') return { status: 200, body: [] };
    if (url.startsWith('/api/answers') && method === 'POST' && url.endsWith('/approve')) return { status: 200, body: { refreshed_drafts: 2, resolved_interests: 1 } };
    if (url.startsWith('/api/answers') && method === 'POST') return { status: 201, body: { id: 7 } };
    return { status: 404, body: { detail: 'not found' } };
  };
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const { status, body } = route(String(input), init?.method ?? 'GET');
    return new Response(JSON.stringify(body), { status });
  });
}

describe('관심사·콘텐츠 화면', () => {
  let fetchMock: ReturnType<typeof mockApi>;
  beforeEach(() => {
    localStorage.clear();
    fetchMock = mockApi(() => localStorage.getItem('reax.role') ?? 'ops');
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('관심사 표·콘텐츠 매칭·미충족·답변 초안을 API 데이터로 보여 준다', async () => {
    render(<App />);
    expect(await screen.findByText(/관심사 추출 결과 · 참석자 3명/)).toBeInTheDocument();
    const table = screen.getByRole('table', { name: '관심사 추출 결과' });
    expect(within(table).getByText('사전 질문 1 · 설문 1')).toBeInTheDocument();
    expect(within(table).getByText('직함·행사 유형 추론')).toBeInTheDocument();
    expect(screen.getByText('콘텐츠 매칭 · AI 교육')).toBeInTheDocument();
    expect(screen.getByText('사내 AI 교육 도입 체크리스트')).toBeInTheDocument();
    expect(screen.getByText('추천 1')).toBeInTheDocument();
    expect(screen.getByText('제외')).toBeInTheDocument();                       // 발송일 이후 글
    expect(screen.getByText(/AI 교육 관심 1명 · 질문에 답하는 글 없음/)).toBeInTheDocument();
    expect(screen.getByText('“교육 비용은 어느 정도인가요?”')).toBeInTheDocument();
    await waitFor(() => expect((screen.getByLabelText('답변 초안') as HTMLTextAreaElement).value).toContain('「사내 AI 교육 도입 체크리스트」'));
    // 담당자 확인이 필요한 항목은 항상 보인다
    expect(screen.getByText('확인 1')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /알림/ })).toHaveTextContent('1');
  });

  it('관심사 행을 누르면 그 관심사의 콘텐츠 매칭으로 바뀐다', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText(/참석자 3명/);
    await user.click(screen.getByText('보안'));
    expect(screen.getByText('콘텐츠 매칭 · 보안')).toBeInTheDocument();
    expect(screen.getByText(/이 관심사로 발행된 글이 없습니다/)).toBeInTheDocument();
  });

  it('운영 매니저가 답변을 등록하면 승인 대기 안내를, 본부장은 바로 승인한다', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText(/참석자 3명/);
    await user.click(screen.getByRole('button', { name: '초안에 반영' }));
    expect(await screen.findByText(/본부장 승인 후/)).toBeInTheDocument();
    const posts = () => fetchMock.mock.calls.filter(([, i]) => i?.method === 'POST').map(([u]) => String(u));
    expect(posts()).toEqual(['/api/answers']);
    cleanup();
    localStorage.setItem('reax.role', 'head');
    render(<App />);
    await screen.findByText(/참석자 3명/);
    await user.click(screen.getByRole('button', { name: '초안에 반영' }));
    expect(await screen.findByText(/승인 완료 · 메일 초안 2건 갱신, 담당자 확인 1건 해소/)).toBeInTheDocument();
    expect(posts()).toContain('/api/answers/7/approve');
  });

  it('영업팀장은 서버 403 안내를 보고 편집 버튼이 비활성이다', async () => {
    localStorage.setItem('reax.role', 'sales');
    render(<App />);
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('이 권한으로는 볼 수 없는'));
    expect(screen.getByRole('button', { name: '분석 다시 실행' })).toBeDisabled();
  });

  it('요청마다 권한 헤더를 보낸다', async () => {
    render(<App />);
    await screen.findByText(/참석자 3명/);
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.headers).toMatchObject({ 'X-Role': 'ops', 'X-User': 'web.ops' });
  });
});
