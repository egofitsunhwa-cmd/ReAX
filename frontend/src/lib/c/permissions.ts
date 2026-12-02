// C(한지원) H-12 권한 표 — 권한정책 v0.9 를 화면에 보여 주기 위한 표 (보여 주기 전용).
// 실제로 막는 일은 각 기능의 서버 코드가 한다 (NFR-007). 담당자가 없는 요구사항(FR-171·172·174)은 넣지 않는다.
import type { Role } from "@/lib/b/role";

export type Access = { level: "yes" | "no" | "partial"; text: string };
export type PermissionRow = {
  feature: string;
  access: Record<Role, Access>;
  /** 요구사항 번호와 노션 담당자 */
  req: string;
  owner: string;
  /** 정책과 노션 원문이 다를 때 */
  note?: string;
};

const yes = (text = "가능"): Access => ({ level: "yes", text });
const no = (text = "없음"): Access => ({ level: "no", text });
const part = (text: string): Access => ({ level: "partial", text });

export const PERMISSIONS: PermissionRow[] = [
  {
    feature: "전체 참가자·연락 기록 조회",
    access: { head: yes(), ops: yes(), sales: part("영업 후보·넘겨받은 고객만") },
    req: "FR-170 · FR-175",
    owner: "이예림",
  },
  {
    feature: "명단·설문 파일 등록",
    access: { head: yes(), ops: yes(), sales: no() },
    req: "FR-173",
    owner: "이예림",
  },
  {
    feature: "현장 메모 쓰기",
    access: { head: yes(), ops: yes(), sales: part("보기만") },
    req: "FR-177",
    owner: "이예림",
    note: "노션 원문은 '세 역할 모두 작성', 권한정책 v0.9 는 영업팀이 행사에 참석하지 않아 보기만",
  },
  {
    feature: "연락 기준 바꾸기",
    access: { head: yes(), ops: part("보기·변경 요청"), sales: no() },
    req: "FR-105",
    owner: "한지원",
  },
  {
    feature: "메일 최종 승인",
    access: { head: yes(), ops: part("본부장이 맡긴 동안"), sales: no() },
    req: "FR-115 · FR-116",
    owner: "한지원",
  },
  {
    feature: "영업팀에 넘기기 · 영업팀 요청",
    access: { head: yes(), ops: yes(), sales: part("영업 후보 맡기만") },
    req: "FR-214 · 매니저 판단 넘기기(번호 미정)",
    owner: "한지원",
  },
  {
    feature: "영업 결과 입력 · 상태 바꾸기",
    access: { head: no("없음 (보기만)"), ops: no("없음 (보기만)"), sales: yes() },
    req: "FR-176",
    owner: "김선화",
  },
  {
    feature: "역할별 화면 · 메뉴 · 사용자·권한 보기",
    access: { head: yes(), ops: yes(), sales: part("영업 화면만") },
    req: "FR-167 · FR-168",
    owner: "한지원 · 이예림 · 김선화 (공동)",
  },
  {
    feature: "사용자 목록 · 역할 바꾸기",
    access: { head: yes(), ops: yes(), sales: no() },
    req: "FR-167",
    owner: "한지원 · 이예림 · 김선화 (공동)",
    note: "내 역할은 다른 사람이 바꿈 · 사용 중인 본부장은 한 명 이상 남김",
  },
];
