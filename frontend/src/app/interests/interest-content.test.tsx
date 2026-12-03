import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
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
  submitAnswer: vi.fn(),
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
  articles: [
    { article_id: "A1", published_at: "2026-09-10", channel: "블로그", title: "사내 AI 교육 도입 체크리스트", topic: "AI 교육", audience: "경영진", url: "https://x", status: "active", status_reason: null },
    { article_id: "A2", published_at: "2026-12-05", channel: "블로그", title: "AI 교육 ROI 측정법", topic: "AI 교육", audience: "HR", url: "https://y", status: "needs_check", status_reason: "미래" },
  ],
  unmet: { "답하는 글이 없는 질문": [{ question: "교육 비용은 어느 정도인가요?", topic: "AI 교육", participants: 1, events: ["E01"], related_article: null, reason: null }], "주제별 미충족 질문 수": [["AI 교육", 1]], "추천 글 없는 관심사": [], "발행 글이 없는 주제": [], "새 주제 제안": [] },
  pending: [],
  answers: [],
};

describe("관심사·콘텐츠 화면", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    actions.submitAnswer.mockResolvedValue({ ok: true, data: { approved: true, refreshed: 2, resolved: 1 } });
    actions.runAnalysis.mockResolvedValue({ ok: true, data: { changed: 5 } });
  });
  afterEach(() => cleanup());

  it("관심사 표·콘텐츠 매칭·미충족·답변 초안을 데이터로 보여 주고 담당자 확인 건수를 남긴다", async () => {
    render(<InterestContent data={DATA} canEdit isHead />);
    expect(screen.getByText(/관심사 추출 결과 · 참석자 3명/)).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "관심사 추출 결과" });
    expect(within(table).getByText("사전 질문 1 · 설문 1")).toBeInTheDocument();
    expect(within(table).getByText("직함·행사 유형 추론")).toBeInTheDocument();
    expect(screen.getByText("콘텐츠 매칭 · AI 교육")).toBeInTheDocument();
    expect(screen.getByText("추천 1")).toBeInTheDocument();
    expect(screen.getByText("제외")).toBeInTheDocument();                      // 발송일 이후 글
    expect(screen.getByText(/AI 교육 관심 1명 · 질문에 답하는 글 없음/)).toBeInTheDocument();
    expect(screen.getByText("확인 1")).toBeInTheDocument();                    // 담당자 확인이 필요한 항목은 항상 보인다
    expect((screen.getByLabelText("답변 초안") as HTMLTextAreaElement).value).toContain("「사내 AI 교육 도입 체크리스트」");
  });

  it("행을 누르면 그 관심사의 콘텐츠 매칭으로 바뀐다", async () => {
    const user = userEvent.setup();
    render(<InterestContent data={DATA} canEdit isHead />);
    await user.click(screen.getByText("보안"));
    expect(screen.getByText("콘텐츠 매칭 · 보안")).toBeInTheDocument();
    expect(screen.getByText(/이 관심사로 발행된 글이 없습니다/)).toBeInTheDocument();
  });

  it("답변 등록은 서버 액션으로 하고, 본부장은 바로 승인되며 영업팀장은 편집할 수 없다", async () => {
    const user = userEvent.setup();
    render(<InterestContent data={DATA} canEdit isHead />);
    await user.click(screen.getByRole("button", { name: "초안에 반영" }));
    await waitFor(() => expect(actions.submitAnswer).toHaveBeenCalledWith(expect.objectContaining({ question: "교육 비용은 어느 정도인가요?", eventId: "E01" })));
    await screen.findByText(/승인 완료 · 메일 초안 2건 갱신, 담당자 확인 1건 해소/);
    expect(refresh).toHaveBeenCalled();
    cleanup();
    render(<InterestContent data={DATA} canEdit={false} isHead={false} />);
    // 분석 버튼은 업데이트가 필요한 참가자가 있을 때만 보이고, 편집 권한이 없으면 누를 수 없다
    expect(screen.queryByRole("button", { name: /분석 업데이트/ })).not.toBeInTheDocument();
    expect(screen.getByText("관심사 분석이 최신입니다")).toBeInTheDocument();
    cleanup();
    render(<InterestContent data={{ ...DATA, pending: [{ participant_id: "p1", reason: "stale" }] }} canEdit={false} isHead={false} />);
    expect(screen.getByRole("button", { name: "분석 업데이트 (1명)" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "초안에 반영" })).toBeDisabled();
  });
});
