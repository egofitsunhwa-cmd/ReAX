import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Exclusions } from "./types";

// FR-106 승인 큐 '제외 N명 → 사람별 사유'. API 는 수신 동의 브랜치에 있어 서버 함수를 흉내 낸다.
const actions = vi.hoisted(() => ({ fetchExclusions: vi.fn() }));
vi.mock("./actions", () => actions);

import { ExclusionsToggle } from "./exclusions";

const data: Exclusions = {
  event_id: "E01", issue_date: null, kind: "custom", kind_label: "맞춤 연락", total: 2,
  by_reason: { "불참": 1, "수신 미동의": 1 },
  people: [
    { participant_id: "p1", name: "홍길동", company: "가나다", job_title: "대표", reason: "불참", note: null, rerouted_to: null },
    { participant_id: "p2", name: "김영희", company: null, job_title: null, reason: "수신 미동의", note: "질문 있음", rerouted_to: "answer" },
  ],
};

afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("ExclusionsToggle", () => {
  it("펼치면 제외 수·사유별 수·사람별 사유를 보여 준다", async () => {
    actions.fetchExclusions.mockResolvedValue({ ok: true, data });
    render(<ExclusionsToggle eventId="E01" kind="custom" />);
    await userEvent.click(screen.getByRole("button", { name: "제외 사유 보기" }));
    expect(actions.fetchExclusions).toHaveBeenCalledWith({ eventId: "E01", issueDate: undefined }, "custom");
    expect(await screen.findByRole("button", { name: /제외 2명/ })).toBeInTheDocument();
    expect(screen.getByText("홍길동 대표")).toBeInTheDocument();
    expect(screen.getByText("질문 있음 · 답변 메일로 감")).toBeInTheDocument();
    expect(screen.getAllByText("수신 미동의 1").length).toBe(1);
  });

  it("수신 동의 기능이 아직 없으면(404) 안내만 보여 준다", async () => {
    actions.fetchExclusions.mockResolvedValue({ ok: false, message: "", missing: true });
    render(<ExclusionsToggle eventId="E01" kind="thank_you" />);
    await userEvent.click(screen.getByRole("button", { name: "제외 사유 보기" }));
    expect(await screen.findByText(/합쳐지면 보입니다/)).toBeInTheDocument();
  });

  it("정기 콘텐츠는 발행일로 묻고, 빠진 사람이 없으면 그렇게 알려 준다", async () => {
    actions.fetchExclusions.mockResolvedValue({ ok: true, data: { ...data, total: 0, by_reason: {}, people: [] } });
    render(<ExclusionsToggle issueDate="2026-10-14" kind="regular" />);
    await userEvent.click(screen.getByRole("button", { name: "제외 사유 보기" }));
    expect(actions.fetchExclusions).toHaveBeenCalledWith({ eventId: undefined, issueDate: "2026-10-14" }, "regular");
    expect(await screen.findByText("이 메일에서 빠진 사람이 없습니다.")).toBeInTheDocument();
  });
});
