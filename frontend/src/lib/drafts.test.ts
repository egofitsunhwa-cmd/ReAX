import { describe, expect, it } from 'vitest';
import type { Draft, InterestRecord, PolicyReport } from '../api/types';
import { buildRows, classify, fmtSchedule, maskEmail, maskedTo, personLabel, policyChecks, summary } from './drafts';

const draft = (id: number, over: Partial<Draft> = {}): Draft => ({
  id, kind: 'thank_you', participant_id: `p${id}000000`, event_id: 'E01', issue_date: null, subject: 's', body: 'b', status: 'ready',
  reasons: [], article_ids: [], personalization: [], policy: null, version: 1, edited_by: null, scheduled_send_at: null,
  sent_at: null, approved_by: null, approved_at: null, delay_reason: null, overdue: false, overdue_days: 0, ...over,
});
const person = (pid: string): InterestRecord => ({
  participant_id: pid, event_id: 'E01', primary_topic: 'T', tags: [{ topic: 'T', source: 'pre_question', evidence: '질문?', confidence: 1, inferred: false }],
  adoption: { level: 'none', evidence: ['설문 Q7: 연락 희망'], reasons: [] },
  recommendation: { article_id: null, title: null, url: null, topic: 'T', reason: '', score: 0, answer_status: '질문 없음' },
  engine: 'rules', needs_review: false, review_reasons: [], new_topic_suggestion: null, edited_by: null,
});

describe('개인정보 표시', () => {
  it('이메일은 가리고, 이름은 "이름 (아이디)" 형식으로 보여 준다', () => {
    const names = new Map([['abcdef123', '홍길동']]);
    expect(maskEmail('abc@a-corp.example')).toBe('a***@a-corp.example');
    expect(personLabel('abcdef123', names)).toBe('홍길동 (abcdef)');
    expect(personLabel('zzzzzz999', names)).toBe('참가자 (zzzzzz)');           // 이름을 모르면 아이디만
    expect(personLabel(null, names)).toBe('구독자');
    expect(maskedTo('홍길동 대표이사님 <hong@x.com>', 'abcdef123', names)).toBe('홍길동 (abcdef) · h***@x.com');
    expect(maskedTo('홍길동 대표이사님 <hong@x.com>', 'abcdef123')).not.toContain('대표이사님');   // 직함·원문 호칭은 쓰지 않는다
    expect(maskedTo('홍길동 <hong@x.com>', 'abcdef123', names)).not.toMatch(/hong@/);
  });
});

describe('classify', () => {
  it('상태·승인·발송 여부로 행 종류를 정한다', () => {
    expect(classify(draft(1))).toBe('send');
    expect(classify(draft(2, { reasons: ['한 통씩 확인 필요: 대표·임원'] }))).toBe('individual');
    expect(classify(draft(3, { reasons: ['한 통씩 확인 필요: 대표·임원'], approved_at: '2026-10-01T00:00:00Z' }))).toBe('send');
    expect(classify(draft(4, { status: 'needs_answer' }))).toBe('limited');
    expect(classify(draft(5, { status: 'blocked' }))).toBe('limited');
    expect(classify(draft(6, { status: 'excluded' }))).toBe('excluded');
    expect(classify(draft(7, { sent_at: '2026-10-01T00:00:00Z' }))).toBe('sent');
  });
});

describe('buildRows', () => {
  it('초안이 없는 사람을 불참(제외)과 누락으로 나누고, 담당자가 볼 것을 앞에 둔다', () => {
    const drafts = [draft(1, { participant_id: 'a' }), draft(2, { participant_id: 'b', status: 'blocked', reasons: ['설문 링크가 비어 있어 승인할 수 없음'] })];
    const people = ['a', 'b', 'c', 'd'].map(person);
    const rows = buildRows({ kind: 'thank_you', drafts, people, attended: new Set(['a', 'b', 'c']) });
    expect(rows.map((r) => [r.participantId, r.kind])).toEqual([['c', 'missing'], ['b', 'limited'], ['a', 'send'], ['d', 'excluded']]);
    expect(rows.find((r) => r.participantId === 'd')?.sub).toBe('불참 · 발송 제외');
    expect(summary(rows, 4)).toEqual({ target: 4, send: 2, excluded: 2 });
  });

  it('맞춤 연락은 초안 없는 참석자를 누락이 아니라 제외로 둔다', () => {
    const rows = buildRows({ kind: 'custom', drafts: [], people: [person('a')], attended: new Set(['a']) });
    expect(rows[0].kind).toBe('excluded');
  });

  it('맞춤 연락 보조 문구에 연락 희망·질문을 보여 준다', () => {
    const rows = buildRows({ kind: 'custom', drafts: [draft(1, { kind: 'custom', participant_id: 'a' })], people: [person('a')], attended: undefined });
    expect(rows[0].sub).toBe('연락 희망 · 질문 1');
  });
});

describe('policyChecks', () => {
  it('규칙 묶음별로 통과·확인·실패를 보여 준다', () => {
    const policy: PolicyReport = {
      passed: false, errors: 1, warnings: 1,
      violations: [{ rule: '과장 표현', severity: 'error', message: '과장' }, { rule: '연락 목적', severity: 'warn', message: '목적' }],
    };
    const by = Object.fromEntries(policyChecks(policy).map((c) => [c.label, c.state]));
    expect(by['과장 · 재촉 표현']).toBe('fail');
    expect(by['연락 목적 명시']).toBe('check');
    expect(by['공식 서비스명 사용']).toBe('pass');
    expect(policyChecks(null)).toEqual([]);
    const need: PolicyReport = { passed: false, errors: 1, warnings: 0, violations: [{ rule: '담당자 답변 필요', severity: 'error', message: '답변 필요' }] };
    expect(policyChecks(need).at(-1)).toMatchObject({ label: '답변 근거 확인', state: 'fail' });
  });

  it('발송 예정 시각을 짧게 보여 준다', () => {
    expect(fmtSchedule('2026-09-28T09:00:00+09:00')).toBe('09.28 09:00');
    expect(fmtSchedule(null)).toBe('-');
  });
});
