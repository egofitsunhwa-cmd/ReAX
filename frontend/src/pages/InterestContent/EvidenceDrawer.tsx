import { useState } from 'react';
import { api } from '../../api/endpoints';
import type { InterestProfile, InterestRecord, TagSource } from '../../api/types';
import { useRole } from '../../context/RoleContext';
import { errorText } from './useInterestData';

const SOURCE_LABEL: Record<TagSource, string> = {
  known_question: '확인된 질문', pre_question: '사전 질문', survey_q5: '설문 Q5', job_title: '직함 추정', event_type: '행사 유형 추정',
};

interface Props {
  title: string;
  records: InterestRecord[];
  topics: string[];
  onClose: () => void;
  onChanged: (message: string) => void;
}

const LIMIT = 30;

export function EvidenceDrawer({ title, records, topics, onClose, onChanged }: Props) {
  return (
    <>
      <div className="overlay" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={title}>
        <div className="drawer-head">
          <h3>{title}</h3>
          <button type="button" className="x" onClick={onClose} aria-label="닫기">×</button>
        </div>
        <div className="drawer-body">
          <p className="muted" style={{ margin: '10px 0 0' }}>
            참가자 {records.length}명{records.length > LIMIT ? ` 중 ${LIMIT}명만 표시` : ''} · 판단 근거는 원문 그대로 보여 드립니다. 이름·이메일은 표시하지 않습니다.
          </p>
          {records.slice(0, LIMIT).map((r) => (
            <Person key={`${r.participant_id}-${r.event_id}`} r={r} topics={topics} onChanged={onChanged} />
          ))}
        </div>
      </aside>
    </>
  );
}

function Person({ r, topics, onChanged }: { r: InterestRecord; topics: string[]; onChanged: (m: string) => void }) {
  const { role, canEdit } = useRole();
  const [profile, setProfile] = useState<InterestProfile | null>(null);
  const [topic, setTopic] = useState(r.primary_topic);
  const [note, setNote] = useState('');
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);

  async function loadProfile() {
    try { setProfile(await api.profile(role, r.participant_id)); } catch (e) { setMsg(errorText(e)); }
  }
  async function save() {
    setBusy(true);
    setMsg('');
    try {
      await api.editInterest(role, r.participant_id, r.event_id, topic, note);
      onChanged(`관심사를 “${topic}”(으)로 수정했습니다. 수정 이력이 남습니다.`);
    } catch (e) {
      setMsg(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  const mainTop = profile?.interests[0];

  return (
    <div className="person">
      <div className="person-top">
        <b>참가자 {r.participant_id.slice(0, 8)} · {r.event_id}</b>
        <span className="tagline">
          <span className="pill green">{r.primary_topic}</span>
          {r.edited_by && <span className="pill blue">담당자 수정</span>}
          {r.needs_review && <span className="pill warn">담당자 확인 필요</span>}
        </span>
      </div>
      <div className="evi">
        {r.tags.slice(0, 3).map((t, i) => (
          <div key={i}>
            <span className="pill gray">{SOURCE_LABEL[t.source]}</span>{' '}
            <q>{t.evidence}</q> → {t.topic} · 신뢰도 {Math.round(t.confidence * 100)}%{t.inferred ? ' (추정)' : ''}
          </div>
        ))}
        <div>추천: {r.recommendation.title ? `「${r.recommendation.title}」` : '추천하지 않음'} · {r.recommendation.reason}</div>
        {r.review_reasons.map((x) => <div key={x} style={{ color: 'var(--warn)' }}>• {x}</div>)}
      </div>
      {!profile ? (
        <button type="button" className="link" style={{ marginTop: 8 }} onClick={() => void loadProfile()}>누적 판단 근거 보기</button>
      ) : (
        <div className="profile">
          <div>핵심 관심사 {mainTop?.interest_id} {mainTop?.topic}{mainTop?.manually_set ? ' (담당자 지정)' : ''}</div>
          <div>질문 {mainTop?.question_record_count ?? 0}건 · 설문 {mainTop?.survey_count ?? 0}건 · 서로 다른 행사 {mainTop?.distinct_question_events ?? 0}곳{mainTop?.repeated_records ? ' (반복)' : ''}{mainTop?.span_days ? ` · ${mainTop.span_days}일 간격` : ''}</div>
          <div>신청 {profile.engagement.registrations}회 · 참석 {profile.engagement.attended}회 · 도입 의향 {profile.adoption_intent.status ?? '없음'}</div>
          {profile.review_reasons.map((x) => <div key={x} style={{ color: 'var(--warn)' }}>• {x}</div>)}
        </div>
      )}
      {canEdit && (
        <div className="edit">
          <select aria-label="관심사 수정" value={topic} onChange={(e) => setTopic(e.target.value)}>
            {topics.map((t) => <option key={t}>{t}</option>)}
          </select>
          <input aria-label="수정 사유" placeholder="수정 사유(선택)" value={note} onChange={(e) => setNote(e.target.value)} />
          <button type="button" className="btn" disabled={busy || topic === r.primary_topic} onClick={() => void save()}>수정</button>
        </div>
      )}
      {msg && <div className="notice err" role="alert">{msg}</div>}
    </div>
  );
}
