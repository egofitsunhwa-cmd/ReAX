import type { ReactNode } from 'react';
import type { Role } from '../api/types';
import { ROLE_LABEL, ROLE_USER, useRole } from '../context/RoleContext';

const NAV: { section: string; items: string[] }[] = [
  { section: '운영', items: ['대시보드', '행사 관리', '데이터 등록'] },
  { section: '참가자', items: ['참가자', '현장 메모'] },
  { section: '후속 연락', items: ['관심사·콘텐츠', '메일 초안', '승인 큐', '발송 일정'] },
  { section: '영업', items: ['영업 인계'] },
  { section: '설정', items: ['연락 기준'] },
];
export type Route = 'interests' | 'drafts';
// 구현된 화면만 이동할 수 있다. 나머지는 준비 중
const ROUTES: Record<string, Route> = { '관심사·콘텐츠': 'interests', '메일 초안': 'drafts' };
export const ROUTE_LABEL: Record<Route, string> = { interests: '관심사·콘텐츠', drafts: '메일 초안' };

export function Sidebar({ eventCount, route, onNavigate }: { eventCount: number; route: Route; onNavigate: (r: Route) => void }) {
  const { role } = useRole();
  return (
    <aside className="sidebar">
      <div className="logo">
        <span className="logo-mark">R</span>
        <span className="logo-word">ReAX</span>
      </div>
      <div className="workspace">
        <small>2026 하반기 · 행사 {eventCount}건</small>
        <strong>행사 후속 관리</strong>
      </div>
      <nav className="nav">
        {NAV.map((g) => (
          <div key={g.section}>
            <div className="nav-section">{g.section}</div>
            {g.items.map((label) => {
              const target = ROUTES[label];
              const active = target === route;
              return (
                <button
                  key={label}
                  type="button"
                  className={`nav-item${active ? ' active' : ''}`}
                  aria-current={active ? 'page' : undefined}
                  aria-disabled={!target}
                  title={target ? undefined : '준비 중인 화면입니다'}
                  onClick={() => { if (target) onNavigate(target); }}
                >
                  <i />
                  {label}
                </button>
              );
            })}
          </div>
        ))}
      </nav>
      <div className="virtual"><i />가상 발송 모드 · 실제 발송 차단</div>
      <div className="user">
        <span className="avatar" />
        <div>
          <b>{ROLE_USER[role]}</b>
          <small>{ROLE_LABEL[role]}</small>
        </div>
      </div>
    </aside>
  );
}

export function Topbar({ alertCount, onAlerts, route }: { alertCount: number; onAlerts: () => void; route: Route }) {
  const { role, setRole } = useRole();
  return (
    <header className="topbar">
      <div className="breadcrumb">후속 연락 / {ROUTE_LABEL[route]}</div>
      <input className="search" placeholder="참가자, 행사, 메일 검색" aria-label="검색" readOnly aria-disabled="true" title="준비 중입니다" />
      <button type="button" className="notif" onClick={onAlerts} title="담당자 확인이 필요한 항목 보기" aria-label={`알림 ${alertCount}건`}>
        알림 <span className="dot">{alertCount}</span>
      </button>
      <button type="button" className="top-btn green" aria-disabled="true" title="준비 중입니다">+ 현장 메모</button>
      <select className="role-select" aria-label="권한 전환(임시)" value={role} onChange={(e) => setRole(e.target.value as Role)} title="로그인 연동 전 임시 권한 전환">
        {(Object.keys(ROLE_LABEL) as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
      </select>
    </header>
  );
}

export function Layout({ sidebar, topbar, children }: { sidebar: ReactNode; topbar: ReactNode; children: ReactNode }) {
  return (
    <div className="app">
      {sidebar}
      <div className="main">
        {topbar}
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
