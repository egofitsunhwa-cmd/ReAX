import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../../App';

const policy = (violations: { rule: string; severity: 'error' | 'warn'; message: string }[] = []) =>
  ({ passed: !violations.some((v) => v.severity === 'error'), errors: violations.filter((v) => v.severity === 'error').length, warnings: violations.filter((v) => v.severity === 'warn').length, violations });
const draft = (id: number, over: Record<string, unknown> = {}) => ({
  id, kind: 'thank_you', participant_id: `p${id}aaaaaa`, event_id: 'E01', issue_date: null, subject: '[이음러닝] 테스트 세미나에 참석해 주셔서 감사합니다',
  body: '{{호칭}}, 안녕하십니까.\n\n감사합니다.\n\n이음러닝 마케팅본부장 {{발신자}} 드림', status: 'ready', reasons: [], article_ids: [], personalization: ['직함 호칭'],
  policy: policy(), version: 1, edited_by: null, scheduled_send_at: '2026-07-10T09:00:00+09:00', sent_at: null, approved_by: null, approved_at: null,
  delay_reason: '승인 지연', overdue: true, overdue_days: 83, ...over,
});
const THANK = [
  draft(1),
  draft(2, { reasons: ['한 통씩 확인 필요: 대표·임원'] }),
  draft(3, { status: 'blocked', reasons: ['만족도 설문 링크가 비어 있어 승인할 수 없음 (FR-198)'] }),
  draft(4, { sent_at: '2026-10-01T09:00:00+09:00', approved_at: '2026-10-01T08:00:00+09:00', approved_by: 'web.head', delay_reason: null, overdue: false }),
];
const person = (pid: string) => ({
  participant_id: pid, event_id: 'E01', primary_topic: 'T', tags: [{ topic: 'T', source: 'pre_question', evidence: '교육 비용은 얼마인가요?', confidence: 1, inferred: false }],
  adoption: { level: 'none', evidence: [], reasons: [] },
  recommendation: { article_id: null, title: null, url: null, topic: 'T', reason: '관심사 일치', score: 0, answer_status: '글로 안내 가능' },
  engine: 'rules', needs_review: false, review_reasons: [], new_topic_suggestion: null, edited_by: null,
});
const MONITOR = [{
  event_id: 'E01', name: '테스트 세미나', event_date: '2026-07-09', ended: true, state: '승인 지연', scheduled_send_at: '2026-07-10T09:00:00+09:00',
  approval_alert_at: '2026-07-10T08:30:00+09:00', approval_alert_due: true, attendees: 5, drafts: 4, by_status: { ready: 3, blocked: 1 }, sent: 1, unsent: 3,
  unapproved: 2, overdue: 3, delay: { '승인 지연': 3 }, missing: 1, missing_participants: ['p5aaaaaa'], materials_approved: false,
  issues: ['예정 시점(07.10 09:00)이 지났는데 승인되지 않은 초안 3건 → 승인 지연 (FR-063, 정책 §6)'],
  auto_send: { event_id: 'E01', enabled: false, updated_by: null, last_run_at: null, last_result: null },
}];

function mockApi(role: () => string, posts: string[], bodies: Record<string, unknown> = {}) {
  const route = (url: string, method: string): { status: number; body: unknown } => {
    const [path, q = ''] = url.split('?');
    if (role() === 'sales') return { status: 403, body: { detail: '영업팀장 권한으로는 사용할 수 없습니다' } };
    if (method === 'POST' || method === 'PUT') posts.push(`${method} ${path}`);
    if (path === '/api/thank-you/E01/auto-send' && method === 'PUT') return { status: 200, body: { event_id: 'E01', enabled: true, updated_by: 'web.head', last_run_at: null, last_result: null } };
    if (path === '/api/thank-you/auto-send/run') return { status: 200, body: [{ event_id: 'E01', virtual: true, sent: 2, not_approved: 1 }] };
    if (path === '/api/thank-you/monitor') return { status: 200, body: MONITOR };
    if (path === '/api/interests') return { status: 200, body: ['p1aaaaaa', 'p2aaaaaa', 'p3aaaaaa', 'p4aaaaaa', 'p5aaaaaa', 'p6aaaaaa'].map(person) };
    if (path === '/api/events/E01') return { status: 200, body: { event_id: 'E01', name: '테스트 세미나', event_type: 't', event_date: '2026-07-09', applications: 6, attended: 5, absent: 1, unknown: 0 } };
    if (path === '/api/events/E01/attendees') return { status: 200, body: ['p1aaaaaa', 'p2aaaaaa', 'p3aaaaaa', 'p4aaaaaa', 'p5aaaaaa'].map((participant_id, i) => ({ participant_id, name: ['홍길동', '김대표', '이설문', '박보냄', '최누락'][i], email: `u${i}@a-corp.example` })) };
    if (path === '/api/drafts' && q.includes('kind=thank_you')) return { status: 200, body: THANK };
    if (path === '/api/drafts') return { status: 200, body: [] };
    const pv = path.match(/^\/api\/drafts\/(\d+)\/preview$/);
    if (pv) return { status: 200, body: { draft_id: Number(pv[1]), kind: 'thank_you', status: 'ready', reasons: [], version: 1, from: '이음러닝 마케팅본부장 김본부 <marketing@ieumlearning.example>', to: '홍길동 대표이사님 <hong@a-corp.example>', subject: '제목', body: '홍길동 대표이사님, 안녕하십니까.', links: [], articles: [], personalization: [], policy: policy() } };
    if (path.startsWith('/api/interests/')) return { status: 200, body: person('p1aaaaaa') };
    if (path.endsWith('/approve') || path.endsWith('/virtual-send')) return { status: 200, body: { approved: 1, needs_individual: 1, sent: 1 } };
    return { status: 404, body: { detail: 'not found' } };
  };
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const r = route(String(input), init?.method ?? 'GET');
    if (init?.body) bodies[`${init.method} ${String(input).split('?')[0]}`] = JSON.parse(String(init.body));
    return new Response(JSON.stringify(r.body), { status: r.status });
  });
}

describe('메일 초안 화면', () => {
  let posts: string[];
  let bodies: Record<string, unknown>;
  beforeEach(() => {
    localStorage.clear();
    window.location.hash = '#/drafts';
    posts = [];
    bodies = {};
    vi.stubGlobal('fetch', mockApi(() => localStorage.getItem('reax.role') ?? 'ops', posts, bodies));
  });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('탭·대상 요약·행 종류(발송/개별/제한/누락/보냄/제외)를 API 데이터로 보여 준다', async () => {
    render(<App />);
    expect(await screen.findByText('대상 6명 · 발송 4 / 제외 2')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /감사 메일/ })).toHaveTextContent('4');
    const list = screen.getByRole('list', { name: '발송 대상 목록' });
    const text = within(list).getAllByRole('listitem').map((r) => r.textContent ?? '');
    expect(text.some((t) => t.includes('개별') && t.includes('대표·임원'))).toBe(true);
    expect(text.some((t) => t.includes('제한') && t.includes('설문 링크가 비어 있어'))).toBe(true);
    expect(text.some((t) => t.includes('누락'))).toBe(true);                               // 참석했는데 초안이 없는 사람
    expect(text.some((t) => t.includes('보냄(가상)'))).toBe(true);
    expect(text.some((t) => t.includes('제외') && t.includes('불참'))).toBe(true);
    expect(text[0]).toMatch(/누락/);                                                      // 담당자가 봐야 할 것이 앞에
    expect(text[0]).toContain('최누락 (p5aaaa)');                                          // 이름 (아이디)
    expect(text.some((t) => t.includes('참가자 (p6aaaa)'))).toBe(true);                    // 이름을 모르는 불참자는 아이디만
    expect(text.join('')).not.toMatch(/@a-corp/);                                          // 이메일은 목록에 없다
    expect(screen.getByText('정책 검사')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: '감사 메일 운영' })).toHaveTextContent('승인 지연');
    expect(screen.getByRole('list', { name: '담당자 확인 필요' })).toHaveTextContent('FR-063');
  });

  it('받는 사람 이메일은 가리고 본문은 토큰 상태이며, 운영 매니저는 승인 요청을 못 누른다', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText(/대상 6명/);
    await user.click(screen.getByText('가상 발송 완료'));                                   // 기본 선택은 담당자가 먼저 볼 '누락' 대상이라 초안 행을 고른다
    await user.click(screen.getByText('대표·임원 · 개별 승인'));
    await waitFor(() => expect((screen.getByLabelText('받는 사람') as HTMLInputElement).value).toMatch(/\*\*\*@a-corp\.example/));
    const to = (screen.getByLabelText('받는 사람') as HTMLInputElement).value;
    expect(to).toContain('김대표 (p2aaaa)');                                              // 이름 (아이디) · 가린 이메일
    expect(to).not.toContain('hong@');
    expect((screen.getByLabelText('본문') as HTMLTextAreaElement).value).toContain('{{호칭}}');
    expect(screen.getByRole('button', { name: '승인 요청' })).toBeDisabled();
  });

  it('본부장은 한 통씩 승인하고 문안 일괄 승인·가상 발송을 호출한다', async () => {
    localStorage.setItem('reax.role', 'head');
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText(/대상 6명/);
    await user.click(screen.getByText('대표·임원 · 개별 승인'));
    await user.click(await screen.findByRole('button', { name: '승인' }));
    await user.click(screen.getByRole('button', { name: '문안 일괄 승인' }));
    await user.click(screen.getByRole('button', { name: '가상 발송' }));
    await waitFor(() => expect(posts).toEqual(expect.arrayContaining(['POST /api/drafts/2/approve', 'POST /api/thank-you/E01/approve', 'POST /api/thank-you/E01/virtual-send'])));
    await screen.findByText(/가상 발송 1건/);                                                // 화면 갱신이 끝난 뒤 종료
  });

  it('보낸 초안은 편집·재생성할 수 없고, 영업팀장은 서버 403 안내를 본다', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText(/대상 6명/);
    await user.click(screen.getByText('가상 발송 완료'));
    expect(screen.getByLabelText('본문')).toHaveAttribute('readonly');
    expect(screen.getByRole('button', { name: '재생성' })).toBeDisabled();
    cleanup();
    localStorage.setItem('reax.role', 'sales');
    render(<App />);
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('이 권한으로는 볼 수 없는'));
  });

  it('목록에서 여러 건을 체크해 선택 승인·선택 가상 발송을 하고, 보낸·제외 건은 고를 수 없다', async () => {
    localStorage.setItem('reax.role', 'head');
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText(/대상 6명/);
    expect(screen.getByRole('checkbox', { name: /박보냄.*선택/ })).toBeDisabled();            // 이미 보낸 초안
    expect(screen.getByRole('checkbox', { name: /참가자 \(p6aaaa\).*선택/ })).toBeDisabled(); // 초안이 없는 불참자
    await user.click(screen.getByRole('checkbox', { name: /홍길동.*선택/ }));
    await user.click(screen.getByRole('checkbox', { name: /김대표.*선택/ }));
    const bulk = screen.getByRole('group', { name: '선택한 초안 일괄 처리' });
    expect(bulk).toHaveTextContent('선택 2건');
    await user.click(within(bulk).getByRole('button', { name: '선택 승인' }));
    await waitFor(() => expect(bodies['POST /api/thank-you/E01/approve']).toEqual({ draft_ids: [1, 2] }));
    await screen.findByText(/선택 승인 1건/);
    await waitFor(() => expect(screen.queryByRole('group', { name: '선택한 초안 일괄 처리' })).not.toBeInTheDocument());   // 처리 후 선택 해제
    await user.click(screen.getByRole('checkbox', { name: '현재 목록 전체 선택' }));
    await user.click(within(screen.getByRole('group', { name: '선택한 초안 일괄 처리' })).getByRole('button', { name: '선택 가상 발송' }));
    await waitFor(() => expect(bodies['POST /api/thank-you/E01/virtual-send']).toEqual({ draft_ids: expect.arrayContaining([1, 2, 3]) }));
    expect((bodies['POST /api/thank-you/E01/virtual-send'] as { draft_ids: number[] }).draft_ids).not.toContain(4);     // 보낸 초안(4)은 빠진다
  });

  it('예약 자동 발송은 본부장만 켜고, 승인된 초안만 보낸다는 안내와 점검 결과를 보여 준다', async () => {
    localStorage.setItem('reax.role', 'head');
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText(/대상 6명/);
    const auto = screen.getByRole('region', { name: '감사 메일 운영' });
    const toggle = within(auto).getByRole('checkbox', { name: /예약 자동 발송/ });
    expect(toggle).not.toBeChecked();
    await user.click(toggle);
    await waitFor(() => expect(bodies['PUT /api/thank-you/E01/auto-send']).toEqual({ enabled: true }));
    await screen.findByText(/승인된 초안만 예정 시각에 가상 발송/);
    cleanup();
    localStorage.setItem('reax.role', 'ops');
    render(<App />);
    await screen.findByText(/대상 6명/);
    expect(within(screen.getByRole('region', { name: '감사 메일 운영' })).getByRole('checkbox', { name: /예약 자동 발송/ })).toBeDisabled();
  });

  it('선택 일괄·자동 발송을 모르는 이전 서버에서는 체크박스와 자동 발송을 막는다 (선택이 행사 전체 처리로 번지지 않게)', async () => {
    const inner = mockApi(() => 'head', posts, bodies);
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const res = await inner(input, init);
      if (String(input) !== '/api/thank-you/monitor') return res;
      const rows = (await res.json()) as Record<string, unknown>[];
      return new Response(JSON.stringify(rows.map(({ auto_send: _drop, ...rest }) => rest)), { status: 200 });
    }));
    localStorage.setItem('reax.role', 'head');
    render(<App />);
    await screen.findByText(/대상 6명/);
    expect(screen.queryAllByRole('checkbox', { name: /선택$/ })).toHaveLength(0);
    expect(screen.queryByRole('checkbox', { name: /예약 자동 발송/ })).not.toBeInTheDocument();
    expect(screen.getByText(/서버가 선택 일괄 처리·예약 자동 발송을 아직 지원하지 않습니다/)).toBeInTheDocument();
  });
});
