// 참가자 화면에서 서버와 브라우저가 함께 쓰는 형식입니다.

export const PAGE_SIZE = 6;

export type Tab = "all" | "duplicate" | "contact" | "unlinked" | "conflict";

export type Filters = {
  tab: Tab;
  query: string;
  eventId: string;
  consent: "" | "opted_in" | "opted_out" | "unknown";
  attendance: "" | "attended" | "absent" | "unknown";
  page: number;
};

export const INITIAL_FILTERS: Filters = {
  tab: "all",
  query: "",
  eventId: "",
  consent: "",
  attendance: "",
  page: 1,
};

export type Tone = "neutral" | "brand" | "info" | "warn" | "danger";
export type Tag = { label: string; tone: Tone };

/** 브라우저에는 가린 이메일만 전달합니다. */
export type Row = {
  id: string;
  name: string;
  email: string;
  affiliation: string;
  history: Tag[];
  consent: Tag | null;
  lastContact: string;
};

export type ParticipantPage = {
  rows: Row[];
  total: number;
  page: number;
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
