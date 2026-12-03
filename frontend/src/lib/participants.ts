// 참가자 화면에서 서버와 브라우저가 함께 쓰는 형식입니다.

export const PAGE_SIZE = 6;

export type Tab = "all" | "duplicate" | "contact" | "unlinked" | "conflict";

export type Filters = {
  tab: Tab;
  query: string;
  eventId: string;
  consent: "" | "opted_in" | "opted_out" | "unknown";
  attendance: "" | "attended" | "absent" | "unknown";
  /** 관심 분야(관심사 분석 결과의 대표 주제) */
  topic: string;
  /** 참석 횟수: 1회 / 2회 이상(재참석) / 한 번도 참석 안 함 */
  visits: "" | "1" | "2+" | "0";
  /** 연락 상태: 연락 이력이 있음 / 없음 */
  contacted: "" | "yes" | "no";
  page: number;
};

export const INITIAL_FILTERS: Filters = {
  tab: "all",
  query: "",
  eventId: "",
  consent: "",
  attendance: "",
  topic: "",
  visits: "",
  contacted: "",
  page: 1,
};

export type Tone = "neutral" | "brand" | "info" | "warn" | "danger";
export type Tag = { label: string; tone: Tone };

export type Row = {
  id: string;
  name: string;
  email: string;
  affiliation: string;
  companySize: string | null;
  rosterContact?: {
    eventId: string;
    company: string | null;
    jobTitle: string | null;
    attendance: Tag;
    consent: Tag;
  };
  survey?: {
    eventId: string;
    respondedAt: string;
    answers: Record<string, string | number | null>;
  };
  history: Tag[];
  consent: Tag | null;
  lastContact: string;
  /** 관심사 분석이 끝난 참가자의 대표 관심 분야 */
  topic: string | null;
};

export type ParticipantPage = {
  rows: Row[];
  total: number;
  page: number;
  /** 관심사 필터 선택지. 관심사 분석 결과를 볼 수 없는 권한이면 비어 있음 */
  topics: string[];
  /** null: 동일인 후보를 조회할 권한이 설정되지 않음 */
  counts: Record<Tab, number | null>;
};

export type MergeProfile = {
  id: string;
  name: string;
  email: string;
  affiliation: string;
  jobTitle: string;
  summary: string;
};

export type MergePreview =
  | { ok: true; profiles: [MergeProfile, MergeProfile] }
  | { ok: false; message: string };

export type MergeResult =
  | { ok: true }
  | { ok: false; message: string; conflict?: boolean };
