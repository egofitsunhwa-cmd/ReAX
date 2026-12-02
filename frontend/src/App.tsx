import { RoleProvider } from './context/RoleContext';
import { InterestContentPage } from './pages/InterestContent/InterestContentPage';

export default function App() {
  return (
    <RoleProvider>
      <InterestContentPage />
    </RoleProvider>
  );
}
