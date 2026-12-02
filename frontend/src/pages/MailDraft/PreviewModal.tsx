import type { DraftPreview } from '../../api/types';
import { maskedTo, type Names } from '../../lib/drafts';

/** 미리보기: 이 화면에서만 이름·직함이 결합된 실제 문안을 보여 준다 (NFR-006). 이메일은 가린다. */
export function PreviewModal({ p, participantId, names, onClose }: { p: DraftPreview; participantId: string | null; names: Names; onClose: () => void }) {
  return (
    <>
      <div className="overlay" onClick={onClose} />
      <div className="modal" role="dialog" aria-modal="true" aria-label="미리보기">
        <div className="drawer-head">
          <h3>미리보기 · 실제 발송 형태 (가상)</h3>
          <button type="button" className="x" onClick={onClose} aria-label="닫기">×</button>
        </div>
        <div className="modal-body">
          <dl className="kv">
            <dt>보내는 사람</dt><dd>{p.from.replace(/<.*>/, '').trim()}</dd>
            <dt>받는 사람</dt><dd>{maskedTo(p.to, participantId, names)}</dd>
            <dt>제목</dt><dd>{p.subject}</dd>
          </dl>
          <pre className="mail-body">{p.body}</pre>
          {p.links.length > 0 && <p className="muted">링크 {p.links.length}개: {p.links.join(' · ')}</p>}
          <p className="muted">이 미리보기에서만 이름·직함이 합쳐집니다. 실제 메일은 보내지 않습니다.</p>
        </div>
      </div>
    </>
  );
}
