import { useEffect, useState } from 'react';
import type { Route } from './components/Shell';
import { RoleProvider } from './context/RoleContext';
import { InterestContentPage } from './pages/InterestContent/InterestContentPage';
import { MailDraftPage } from './pages/MailDraft/MailDraftPage';

// 화면이 둘뿐이라 주소 해시(#/drafts)로 전환한다. 새로고침해도 같은 화면이 열린다.
const fromHash = (): Route => (window.location.hash === '#/drafts' ? 'drafts' : 'interests');

export default function App() {
  const [route, setRoute] = useState<Route>(fromHash);
  useEffect(() => {
    const on = () => setRoute(fromHash());
    window.addEventListener('hashchange', on);
    return () => window.removeEventListener('hashchange', on);
  }, []);
  const go = (r: Route) => { window.location.hash = r === 'drafts' ? '#/drafts' : '#/interests'; };
  return (
    <RoleProvider>
      {route === 'drafts' ? <MailDraftPage onNavigate={go} /> : <InterestContentPage onNavigate={go} />}
    </RoleProvider>
  );
}
