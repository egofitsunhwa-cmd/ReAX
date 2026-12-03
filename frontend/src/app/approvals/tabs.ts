// 승인 큐 탭: 메일 종류로만 나눈다. 이름과 순서는 메일 초안 화면(lib/b/drafts.ts KIND_LABEL)과 같다.
// 공통·일괄·개별(승인 방식)은 탭이 아니라 각 줄의 칩으로 보여 준다.
import type { MailKind } from "./types";

export type Tab = "all" | MailKind | "rejected";

export const TABS: { key: Tab; label: string }[] = [
  { key: "all", label: "전체" }, { key: "thank_you", label: "감사 메일" }, { key: "custom", label: "맞춤 연락" },
  { key: "answer", label: "답변 메일" }, { key: "regular", label: "정기 콘텐츠" }, { key: "newsletter", label: "뉴스레터" },
  { key: "rejected", label: "반려" },
];

export const isTab = (v: string): v is Tab => TABS.some((t) => t.key === v);

/** 이 탭에 이 종류의 메일이 들어가는지 */
export const inTab = (tab: Tab, kind: MailKind) => tab === "all" || kind === tab;
