import type { Draft, DraftKind, InterestRecord, PolicyReport } from './types';
import { questionOf } from './aggregate';

// ---- 개인정보 표시 ------------------------------------------------------------------------------------------
/** 이메일은 화면에 가려서 보여 준다 (a***@a-corp.example). 이름은 목록에 쓰지 않는다. */
export function maskEmail(email: string): string {
  const [local, domain] = email.split('@');
  if (!domain) return '이메일 없음';
  return `${local.slice(0, 1)}***@${domain}`;
}

/** 참가자 아이디 → 이름. 서버에서 클라이언트로 넘길 수 있게 Map 이 아니라 일반 객체로 둔다. */
export type Names = Record<string, string>;

/** "홍길동 (a07bab)" — 이름을 앞에, 참가자 아이디(앞 6자리)를 괄호에. 이름을 모르면 "참가자 (a07bab)". */
export function personLabel(id: string | null, names?: Names): string {
  if (!id) return '구독자';
  return `${names?.[id] ?? '참가자'} (${id.slice(0, 6)})`;
}

/** 미리보기 `to` ("홍길동 대표이사님 <a@b.com>") 에서 이메일은 가리고, 이름은 목록과 같은 "이름 (아이디)" 형식으로 보여 준다. */
export function maskedTo(to: string, participantId: string | null, names?: Names): string {
  const m = to.match(/<([^>]+)>/);
  return `${personLabel(participantId, names)} · ${m ? maskEmail(m[1]) : '이메일 없음'}`;
}

// ---- 목록 행 분류 -------------------------------------------------------------------------------------------
export type RowKind = 'send' | 'individual' | 'held' | 'limited' | 'missing' | 'sent' | 'excluded';

export const ROW_LABEL: Record<RowKind, { label: string; cls: string }> = {
  send: { label: '발송', cls: 'green' },
  individual: { label: '개별', cls: 'red' },
  held: { label: '보류', cls: 'warn' },
  limited: { label: '제한', cls: 'warn' },
  missing: { label: '누락', cls: 'red' },
  sent: { label: '보냄(가상)', cls: 'teal' },
  excluded: { label: '제외', cls: 'gray' },
};
// 담당자가 봐야 하는 것(누락·제한·개별)을 앞에, 그다음 발송, 보냄, 제외
const ORDER: RowKind[] = ['missing', 'limited', 'held', 'individual', 'send', 'sent', 'excluded'];

const INDIVIDUAL = '한 통씩 확인 필요: ';
export const individualWhy = (d: Draft): string | null => {
  const r = d.reasons.find((x) => x.startsWith(INDIVIDUAL));
  return r ? r.slice(INDIVIDUAL.length) : null;
};

export function classify(d: Draft): RowKind {
  if (d.status === 'excluded') return 'excluded';
  if (d.sent_at) return 'sent';
  if (d.status === 'needs_answer' || d.status === 'blocked') return 'limited';
  if (d.sales_hold) return 'held';
  if (individualWhy(d) && !d.approved_at) return 'individual';
  return 'send';
}

export interface Row {
  key: string;
  participantId: string | null;
  kind: RowKind;
  sub: string;
  draft: Draft | null;
}

/** 목록의 보조 문구. 담당자가 왜 이 상태인지 바로 알 수 있게 사유를 앞에 둔다. */
export function subText(d: Draft, rec?: InterestRecord): string {
  const kind = classify(d);
  const why = individualWhy(d);
  const q = rec ? questionOf(rec) : null;
  const first = d.reasons.find((r) => !r.startsWith('발표 자료 링크 제외') && !r.startsWith(INDIVIDUAL));
  if (kind === 'sent') return '가상 발송 완료';
  if (kind === 'held') return '영업팀에 넘어감 · 승인 현황에서 한 통씩';
  if (kind === 'individual') return `${why} · 개별 승인`;
  if (kind === 'limited') return first ? first.replace(/\s*\(.*?\)\s*$/, '') : '담당자 확인 필요';
  if (kind === 'excluded') return first ?? '발송 제외';
  if (d.kind === 'custom') {
    const contact = rec?.adoption.evidence.some((e) => e.includes('연락 희망'));
    return [contact ? '연락 희망' : null, q ? '질문 1' : '질문 없음', d.approved_at ? '승인됨' : '승인 전'].filter(Boolean).join(' · ');
  }
  const approval = d.approved_at ? '승인됨' : '승인 전';
  if (d.kind === 'answer') return `질문 답변만 · 서비스 소개 없음 · ${approval}`;
  if (d.kind === 'regular' || d.kind === 'newsletter') return `${d.article_ids.length ? `글 ${d.article_ids.length}편` : '글 없음'} · ${approval}`;
  const parts = [d.personalization.includes('재참석 안내') ? '재참석' : '참석', d.approved_at ? '승인됨' : '승인 전'];
  return parts.join(' · ');
}

export interface BuildInput {
  kind: DraftKind;
  drafts: Draft[];
  /** 그 행사의 신청자(관심사 분석 대상) — 감사·맞춤 목록의 전체 대상 */
  people: InterestRecord[];
  attended: Set<string> | undefined; // 클라이언트에서 배열로부터 만든다
}

/** 대상 전체를 행으로 만든다. 초안이 없는 사람은 '제외'(불참 등) 또는 '누락'(참석했는데 초안 없음)으로 남긴다. */
export function buildRows({ kind, drafts, people, attended }: BuildInput): Row[] {  // 이름은 화면에서 personLabel(id, names)로 붙인다
  const recs = new Map(people.map((r) => [r.participant_id, r]));
  const rows: Row[] = drafts.map((d) => ({
    key: `d${d.id}`, participantId: d.participant_id, kind: classify(d),
    sub: subText(d, d.participant_id ? recs.get(d.participant_id) : undefined), draft: d,
  }));
  if (kind === 'thank_you' || kind === 'custom') {                 // 답변 메일·정기 콘텐츠·뉴스레터는 초안이 있는 사람만 보여 준다
    const have = new Set(drafts.map((d) => d.participant_id));
    for (const p of people) {
      if (have.has(p.participant_id)) continue;
      const absent = attended ? !attended.has(p.participant_id) : false;
      const missing = kind === 'thank_you' && !absent && attended !== undefined;
      rows.push({
        key: `p${p.participant_id}`, participantId: p.participant_id, draft: null,
        kind: missing ? 'missing' : 'excluded',
        sub: missing ? '참석했지만 초안이 없음 → 다시 생성 필요'
          : absent ? '불참 · 발송 제외' : kind === 'custom' ? '맞춤 연락 대상 아님 (미동의자는 답변 메일 또는 감사 메일만)' : '발송 제외',
      });
    }
  }
  return rows.sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind));
}

/** 일괄 선택할 수 있는 행: 초안이 있고, 아직 보내지 않았고, 발송 제외가 아닌 것 */
export const isSelectable = (r: Row): boolean => !!r.draft && !r.draft.sent_at && r.draft.status !== 'excluded' && r.kind !== 'held';

export function summary(rows: Row[], targetCount: number) {
  const send = rows.filter((r) => r.draft && r.kind !== 'excluded').length;
  return { target: Math.max(targetCount, rows.length), send, excluded: Math.max(targetCount, rows.length) - send };
}

// ---- 정책 검사 ----------------------------------------------------------------------------------------------
export type CheckState = 'pass' | 'check' | 'fail';
export interface CheckRow { label: string; state: CheckState; note?: string }

const GROUPS: { label: string; rules: string[] }[] = [
  { label: '공식 문체 · 수신자 호칭', rules: ['공식 문체', '수신자 호칭'] },
  { label: '연락 목적 명시', rules: ['연락 목적'] },
  { label: '공식 서비스명 사용', rules: ['공식 서비스명'] },
  { label: '과장 · 재촉 표현', rules: ['과장 표현', '재촉 표현', '느낌표', '이모지'] },
  { label: '고객사 정보 노출 없음', rules: ['고객사 정보'] },
  { label: '수신 동의 · 연락 횟수', rules: ['수신 동의', '요청 사항', '다음 할 일'] },
];

export function policyChecks(policy: PolicyReport | null): CheckRow[] {
  if (!policy) return [];
  const rows = GROUPS.map(({ label, rules }) => {
    const hits = policy.violations.filter((v) => rules.includes(v.rule));
    const state: CheckState = hits.some((v) => v.severity === 'error') ? 'fail' : hits.length ? 'check' : 'pass';
    return { label, state, note: hits[0]?.message };
  });
  // 답변 근거가 없어 담당자가 채워야 하는 경우에만 별도 행으로 보여 준다 (통과한 것처럼 보이지 않게)
  const need = policy.violations.find((v) => v.rule === '담당자 답변 필요');
  return need ? [...rows, { label: '답변 근거 확인', state: 'fail' as CheckState, note: need.message }] : rows;
}

export const policyCount = (policy: PolicyReport | null) => (policy ? policy.errors + policy.warnings : 0);

// ---- 일정 표시 ----------------------------------------------------------------------------------------------
export function fmtSchedule(iso: string | null): string {
  if (!iso) return '-';
  const m = iso.match(/^\d{4}-(\d{2})-(\d{2})T(\d{2}:\d{2})/);
  return m ? `${m[1]}.${m[2]} ${m[3]}` : iso;
}

/** 탭 이름. 맞춤 연락과 답변 메일은 받는 사람(수신 동의 여부)으로 갈린다 (정책 §2) */
export const KIND_LABEL: Record<DraftKind, string> = {
  thank_you: '감사 메일',
  custom: '맞춤 연락',
  answer: '답변 메일',
  regular: '정기 콘텐츠',
  newsletter: '뉴스레터',
};

/** 메일 종류별 발송 정책 (메일 정책 v1.0 §2·§3·§6). 일정 값은 data/reference/send_schedule.json 과 같아야 한다 */
export const KIND_POLICY: Record<DraftKind, { target: string; timing: string; approval: string }> = {
  thank_you: {
    target: '참석자 전원, 행사마다 1통',
    timing: '행사 다음 날 09:00 (휴일이면 다음 영업일) · 08:30까지 미승인이면 알림',
    approval: '본부장이 행사마다 문안 1번 · 대표·임원, 연락 요청자, 검사 경고는 한 통씩',
  },
  custom: {
    target: '참석한 수신 동의자 (질문이 없어도)',
    timing: '목표 행사 후 영업일 3일째 09:00 · 늦어도 7일 · 목표 하루 전부터 알림',
    approval: '본부장 · 대표·임원, 연락 요청자, 검사 경고는 한 통씩 · 영업팀에 넘어간 고객은 보류',
  },
  answer: {
    target: '참석한 미동의자 중 질문한 분 (현장에서 답한 질문은 제외) · 서비스 소개 없음',
    timing: '답이 승인되면 발송 예정일(행사 후 영업일 3일째 09:00)에 · 늦어도 7일',
    approval: '본부장이 한 통씩 · 영업팀에 넘어간 고객은 보류',
  },
  regular: {
    target: '수신 동의자 (불참 포함), 관심에 맞는 새 글 최대 3편',
    timing: '2주에 한 번 월요일 09:00 (공휴일이면 다음 영업일) · 직전 금요일 15:00까지 미승인이면 알림',
    approval: '본부장이 회차마다 문안 1번',
  },
  newsletter: {
    target: '수신 동의자, 모두 같은 내용',
    timing: '매월 첫째 월요일 09:00 · 직전 금요일 15:00까지 미승인이면 알림',
    approval: '본부장이 회차마다 문안 1번',
  },
};

export const isIssueKind = (k: DraftKind): boolean => k === 'regular' || k === 'newsletter';
