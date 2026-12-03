import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { InterestRecord } from "@/lib/b/types";

const actions = vi.hoisted(() => ({ submitAnswer: vi.fn() }));
vi.mock("./actions", () => actions);

import { AnswerPanel } from "./answer-panel";

const rec = (id: string, question: string, status: InterestRecord["recommendation"]["answer_status"] = "담당자 답변 필요"): InterestRecord => ({
  participant_id: id, event_id: "E01", primary_topic: "AI 교육", tags: [{ topic: "AI 교육", source: "pre_question", evidence: question, confidence: 0.9, inferred: false }],
  adoption: { level: "none", evidence: [], reasons: [] },
  recommendation: { article_id: "A1", title: "도입 체크리스트", url: null, topic: "AI 교육", reason: "", score: 0, answer_status: status },
  engine: "rules", needs_review: true, review_reasons: [], new_topic_suggestion: null, edited_by: null,
});
const props = {
  records: [rec("p1", "비용은 어느 정도인가요?"), rec("p2", "비용은 어느 정도인가요?"), rec("p3", "기간은 얼마나 걸리나요?"), rec("p4", "이미 글로 안내", "글로 안내 가능")],
  answers: [], names: { p1: "홍길동", p2: "김대표" }, eventNames: { E01: "테스트 세미나" }, onApplied: vi.fn(),
};

describe("답변이 필요한 질문", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    actions.submitAnswer.mockResolvedValue({ ok: true, data: { approved: true, refreshed: 2, resolved: 2 } });
  });
  afterEach(() => cleanup());

  it("답이 필요한 질문만 모으고, 담당자가 쓰기 전에는 승인할 수 없다", async () => {
    const user = userEvent.setup();
    render(<AnswerPanel {...props} canEdit isHead />);
    expect(screen.getByText(/답변이 필요한 질문 2종 · 참가 3건/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "답변하기" }));
    expect(screen.queryByText("이미 글로 안내")).not.toBeInTheDocument();
    expect(screen.getByText(/물어본 사람: 홍길동 \(테스트 세미나\), 김대표/)).toBeInTheDocument();
    expect((screen.getByLabelText("답변 입력") as HTMLTextAreaElement).value).toBe("");
    const submit = screen.getByRole("button", { name: "승인하고 초안에 반영" });
    expect(submit).toBeDisabled();
    await user.type(screen.getByLabelText("답변 입력"), "담당자가 견적을 안내드리겠습니다.");
    await user.click(submit);
    await waitFor(() => expect(actions.submitAnswer).toHaveBeenCalledWith(expect.objectContaining({ question: "비용은 어느 정도인가요?", eventId: "E01" })));
    expect(props.onApplied).toHaveBeenCalledWith("승인 완료 · 메일 초안 2건 갱신, 담당자 확인 2건 해소");
  });

  it("운영 매니저는 등록만 하고, 질문이 없으면 아무것도 보이지 않는다", async () => {
    const user = userEvent.setup();
    const { container, rerender } = render(<AnswerPanel {...props} canEdit isHead={false} />);
    await user.click(screen.getByRole("button", { name: "답변하기" }));
    expect(screen.getByRole("button", { name: "답변 등록 (본부장 승인 요청)" })).toBeInTheDocument();
    rerender(<AnswerPanel {...props} records={[]} canEdit isHead={false} />);
    expect(container).toBeEmptyDOMElement();
  });
});
