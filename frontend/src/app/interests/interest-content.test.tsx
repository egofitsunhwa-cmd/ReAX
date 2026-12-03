import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { InterestRecord, Tag } from "@/lib/b/types";

import type { InterestsData } from "./data";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));
const actions = vi.hoisted(() => ({
  runAnalysis: vi.fn(),
  editInterest: vi.fn(),
  fetchProfile: vi.fn(),
}));
vi.mock("./actions", () => actions);

import { InterestContent } from "./interest-content";

const tag = (topic: string, source: Tag["source"], evidence: string, inferred = false): Tag => ({ topic, source, evidence, confidence: 0.9, inferred });
const rec = (id: string, topic: string, tags: Tag[], over: Partial<InterestRecord> = {}, status: InterestRecord["recommendation"]["answer_status"] = "질문 없음", article: string | null = null): InterestRecord => ({
  participant_id: id, event_id: "E01", primary_topic: topic, tags,
  adoption: { level: "none", evidence: [], reasons: [] },
  recommendation: { article_id: article, title: article ? "사내 AI 교육 도입 체크리스트" : null, url: null, topic, reason: article ? "관심사 일치 · 질문과 제목 유사도 0.50" : "", score: 0, answer_status: status },
  engine: "rules", needs_review: false, review_reasons: [], new_topic_suggestion: null, edited_by: null, ...over,
});
const DATA: InterestsData = {
  records: [
    rec("p1", "AI 교육", [tag("AI 교육", "pre_question", "교육 비용은 어느 정도인가요?")], { needs_review: true, review_reasons: ["담당자 답변 필요: 확인"] }, "담당자 답변 필요", "A1"),
    rec("p2", "AI 교육", [tag("AI 교육", "survey_q5", "AI 교육")]),
    rec("p3", "보안", [tag("보안", "job_title", "대표 → 경영진", true)]),
  ],
  events: [{ event_id: "E01", name: "테스트 세미나", event_type: "t", event_date: "2026-07-09", applications: 3, attended: 3, absent: 0, unknown: 0 }],
  attendees: { E01: ["p1", "p2", "p3"] },
  names: { p1: "홍길동", p2: "김설문", p3: "박대표" },
  articles: [
    { article_id: "A1", published_at: "2026-09-10", channel: "블로그", title: "사내 AI 교육 도입 체크리스트", topic: "AI 교육", audience: "경영진", url: "https://x", status: "active", status_reason: null },
    { article_id: "A2", published_at: "2026-12-05", channel: "블로그", title: "AI 교육 ROI 측정법", topic: "AI 교육", audience: "HR", url: "https://y", status: "needs_check", status_reason: "미래" },
  ],
  pending: [],
};

describe("관심사·콘텐츠 화면", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    actions.runAnalysis.mockResolvedValue({ ok: true, data: { changed: 5 } });
  });
  afterEach(() => cleanup());

  it("관심사 분포와 발행 글을 보여 주고, 답변이 필요한 질문과 답변 작성은 여기에 없다", () => {
    render(<InterestContent data={DATA} canEdit />);
    expect(screen.getByText(/관심사 분포 · 전체 행사 참석 3건/)).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "관심사 분포" });
    expect(within(table).getByText("사전 질문 1 · 설문 1")).toBeInTheDocument();
    expect(within(table).getByText("직함·행사 유형 추론")).toBeInTheDocument();
    const articles = screen.getByRole("table", { name: "발행 글" });
    expect(within(articles).getByText("1건")).toBeInTheDocument();
    expect(within(articles).getByText("제외")).toBeInTheDocument(); // 발송일 이후 글
    expect(screen.queryByText(/답할 글이 부족한 질문/)).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("관심사 행을 누르면 발행 글이 그 주제로 좁혀진다", async () => {
    const user = userEvent.setup();
    render(<InterestContent data={DATA} canEdit />);
    await user.click(within(screen.getByRole("table", { name: "관심사 분포" })).getByText("보안"));
    expect(screen.getByText("발행 글 · 0편")).toBeInTheDocument();
    expect(screen.getByText(/이 주제로 발행한 글이 없습니다/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("글 주제 선택"), "");
    expect(screen.getByText("발행 글 · 2편")).toBeInTheDocument();
  });

  it("분석 업데이트 버튼은 필요한 참가자가 있을 때만 보이고, 편집 권한이 없으면 누를 수 없다", () => {
    render(<InterestContent data={DATA} canEdit={false} />);
    expect(screen.queryByRole("button", { name: /분석 업데이트/ })).not.toBeInTheDocument();
    expect(screen.getByText("관심사 분석이 최신입니다")).toBeInTheDocument();
    cleanup();
    render(<InterestContent data={{ ...DATA, pending: [{ participant_id: "p1", reason: "stale" }] }} canEdit={false} />);
    expect(screen.getByRole("button", { name: "분석 업데이트 (1명)" })).toBeDisabled();
  });

  it("답변이 필요한 항목은 여기서 세지 않고(메일 초안에서 처리), 관심사 확인 항목만 이름으로 보여 준다", async () => {
    const user = userEvent.setup();
    render(<InterestContent data={DATA} canEdit />);
    expect(screen.queryByRole("button", { name: /관심사 확인/ })).not.toBeInTheDocument(); // p1 은 답변만 필요
    cleanup();
    const unsure = rec("p3", "보안", [tag("보안", "job_title", "대표 → 경영진", true)], { needs_review: true, review_reasons: ["새 직함 매핑 확인 필요"] });
    render(<InterestContent data={{ ...DATA, records: [DATA.records[0], DATA.records[1], unsure] }} canEdit />);
    await user.click(screen.getByRole("button", { name: /관심사 확인 1/ }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(/관심사 분류가 확실하지 않습니다: 새 직함 매핑 확인 필요/)).toBeInTheDocument();
    expect(within(dialog).getByText("박대표")).toBeInTheDocument();
    expect(within(dialog).queryByText(/교육 비용은 어느 정도인가요/)).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "사람별 근거 보기" }));
    expect(within(dialog).queryByRole("combobox")).not.toBeInTheDocument(); // 관심사 수정은 참가자 상세에서 한다
    expect(within(dialog).getByRole("link", { name: "참가자 상세에서 관심사 수정" })).toHaveAttribute("href", "/participants/p3");
    expect(dialog.textContent).not.toMatch(/참가자 p3/);
  });
});
