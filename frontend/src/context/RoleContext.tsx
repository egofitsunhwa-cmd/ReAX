import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import type { Role } from '../api/types';

export const ROLE_LABEL: Record<Role, string> = { head: '본부장', ops: '운영 매니저', sales: '영업팀장' };
export const ROLE_USER: Record<Role, string> = { head: '김본부 (가상)', ops: '이운영 (가상)', sales: '박영업 (가상)' };

interface RoleCtx {
  role: Role;
  setRole: (r: Role) => void;
  /** 관심사 분석 실행·수정은 본부장·운영 매니저만 (서버도 같은 규칙으로 검증한다). */
  canEdit: boolean;
}

const Ctx = createContext<RoleCtx | null>(null);
const KEY = 'reax.role';

function initialRole(): Role {
  try {
    const v = localStorage.getItem(KEY);
    if (v === 'head' || v === 'ops' || v === 'sales') return v;
  } catch { /* 저장소를 못 쓰는 환경 */ }
  return 'ops';
}

// 로그인(feature/security)이 붙기 전까지의 임시 권한 전환. 서버는 X-Role 헤더로 권한을 검증한다.
export function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRoleState] = useState<Role>(initialRole);
  const value = useMemo<RoleCtx>(
    () => ({
      role,
      canEdit: role !== 'sales',
      setRole: (r) => {
        try { localStorage.setItem(KEY, r); } catch { /* 무시 */ }
        setRoleState(r);
      },
    }),
    [role],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useRole(): RoleCtx {
  const v = useContext(Ctx);
  if (!v) throw new Error('RoleProvider 안에서 사용하세요');
  return v;
}
