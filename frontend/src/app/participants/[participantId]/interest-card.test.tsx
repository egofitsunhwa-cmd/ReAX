import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { InterestRecord } from "@/lib/b/types";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
const actions = vi.hoisted(() => ({ editInterest: vi.fn() }));
vi.mock("../../interests/actions", () => actions);

import { InterestCard } from "./interest-card";

const rec = (event_id: string, primary_topic: string, needs_review: boolean): InterestRecord => ({
  participant_id: "p1", event_id, primary_topic, tags: [], adoption: { level: "none", evidence: [], reasons: [] },
  recommendation: { article_id: null, title: null, url: null, topic: null, reason: "", score: 0, answer_status: "질문 없음" },
  engine: "rules", needs_review, review_reasons: [], new_topic_suggestion: null, edited_by: null,
});

describe("참가자 상세 관심사 수정", () => {
  afterEach(() => cleanup());

  it("확인이 남은 행사를 먼저 고르고, 다른 행사로 바꿔 수정할 수 있다", async () => {
    actions.editInterest.mockResolvedValue({ ok: true });
    const user = userEvent.setup();
    render(<InterestCard profile={null} message="" records={[rec("E05", "보안", false), rec("E01", "AI 교육", true)]} topics={["AI 교육", "보안"]} canEdit eventNames={{ E01: "서울 특강", E05: "설명회" }} />);
    await user.click(screen.getByRole("button", { name: "수정" }));
    expect(screen.getByLabelText("수정할 행사")).toHaveValue("E01");
    await user.selectOptions(screen.getByLabelText("수정할 행사"), "E05");
    await user.selectOptions(screen.getByLabelText("관심사 수정"), "AI 교육");
    await user.click(screen.getByRole("button", { name: "저장" }));
    await waitFor(() => expect(actions.editInterest).toHaveBeenCalledWith("p1", "E05", "AI 교육", ""));
  });
});
