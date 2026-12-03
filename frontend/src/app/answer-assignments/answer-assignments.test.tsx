import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { assigneeText, countAnswers, eventsOf, filterAnswers, type NeededAnswer } from "@/lib/c/answers";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));

const actions = vi.hoisted(() => ({ assignAnswer: vi.fn(), unassignAnswer: vi.fn(), writeAnswer: vi.fn() }));
vi.mock("./actions", () => actions);

import { AnswerAssignments } from "./answer-assignments";

const row = (id: number, over: Partial<NeededAnswer> = {}): NeededAnswer => ({
  draft_id: id, event_id: "E01", event_name: "테스트 세미나", question: `교육 비용은 얼마인가요 ${id}?`, status: "needs_answer",
  assigned: false, assignee_role: "ops", assignee_name: null, note: null, assigned_by: null, assigned_at: null, state: "open",
  participant_id: `p${id}`, name: `홍길동${id}`, company: "회사", ...over,
});
const ROWS = [
  row(1),
  row(2, { assigned: true, assignee_role: "sales", assignee_name: "박영업", note: "가격 질문", assigned_by: "web.head" }),
  row(3, { event_id: "E02", event_name: "두 번째 세미나" }),
];

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("답변 담당 순수 함수", () => {
  it("담당 문구·집계·필터", () => {
    expect(assigneeText({ assignee_role: "ops", assignee_name: null })).toBe("운영 매니저");
    expect(assigneeText({ assignee_role: "sales", assignee_name: "박영업" })).toBe("영업팀장 · 박영업");
    expect(countAnswers(ROWS)).toEqual({ total: 3, ops: 2, sales: 1, assigned: 1 });
    expect(filterAnswers(ROWS, "E02", null).map((r) => r.draft_id)).toEqual([3]);
    expect(filterAnswers(ROWS, "", "sales").map((r) => r.draft_id)).toEqual([2]);
    expect(eventsOf(ROWS)).toEqual([{ id: "E01", name: "테스트 세미나" }, { id: "E02", name: "두 번째 세미나" }]);
  });
});

describe("답변 담당 화면", () => {
  it("본부장: 목록·집계·담당 표시가 보이고 지정 안 된 건은 기본 담당(운영 매니저)", () => {
    render(<AnswerAssignments rows={ROWS} role="head" />);
    expect(screen.getByRole("heading", { name: "답변 담당" })).toBeInTheDocument();
    expect(screen.getByText("답이 필요한 질문", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("영업팀장 · 박영업")).toBeInTheDocument();
    expect(screen.getByText("메모 · 가격 질문")).toBeInTheDocument();
    expect(screen.getAllByText("지정 없음 · 기본 담당")).toHaveLength(2);
    expect(screen.getByText("홍길동1")).toBeInTheDocument();
  });

  it("본부장: 담당을 지정한다 (영업팀장 선택 → 이름·메모 → 지정)", async () => {
    const user = userEvent.setup();
    actions.assignAnswer.mockResolvedValue({ ok: true, data: {} });
    render(<AnswerAssignments rows={ROWS} role="head" />);
    const first = screen.getByText("교육 비용은 얼마인가요 1?").closest("tr")!;
    await user.click(within(first).getByRole("button", { name: "담당 지정" }));
    const dialog = screen.getByRole("dialog", { name: "답 담당 지정" });
    expect(within(dialog).getByText("교육 비용은 얼마인가요 1?")).toBeInTheDocument();
    expect(within(dialog).getByRole("radio", { name: "영업팀장" })).toBeChecked();      // 기본이 운영 매니저라 바꾸려는 것으로 보고 영업팀장을 미리 고른다
    await user.type(within(dialog).getByLabelText(/담당자 이름/), "박영업");
    await user.type(within(dialog).getByLabelText(/메모/), "제품 가격");
    await user.click(within(dialog).getByRole("button", { name: "지정" }));
    await waitFor(() => expect(actions.assignAnswer).toHaveBeenCalledWith(1, "sales", "박영업", "제품 가격"));
    expect(await screen.findByText("영업팀장에게 답 작성을 맡겼습니다.")).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("지정된 건은 담당 변경·지정 풀기, 풀면 안내가 나온다", async () => {
    const user = userEvent.setup();
    actions.unassignAnswer.mockResolvedValue({ ok: true, data: null });
    render(<AnswerAssignments rows={ROWS} role="head" />);
    const assigned = screen.getByText("교육 비용은 얼마인가요 2?").closest("tr")!;
    expect(within(assigned).getByRole("button", { name: "담당 변경" })).toBeInTheDocument();
    await user.click(within(assigned).getByRole("button", { name: "지정 풀기" }));
    await waitFor(() => expect(actions.unassignAnswer).toHaveBeenCalledWith(2));
    expect(await screen.findByText(/다시 운영 매니저가 먼저 씁니다/)).toBeInTheDocument();
    const fresh = screen.getByText("교육 비용은 얼마인가요 1?").closest("tr")!;
    expect(within(fresh).queryByRole("button", { name: "지정 풀기" })).not.toBeInTheDocument();   // 지정 안 된 건에는 풀기가 없다
  });

  it("지정에 실패하면 팝업 안에 이유를 보여 주고 창은 그대로 둔다", async () => {
    const user = userEvent.setup();
    actions.assignAnswer.mockResolvedValue({ ok: false, message: "'답변 필요' 상태의 답변 메일만 담당을 지정할 수 있습니다" });
    render(<AnswerAssignments rows={ROWS} role="head" />);
    await user.click(within(screen.getByText("교육 비용은 얼마인가요 1?").closest("tr")!).getByRole("button", { name: "담당 지정" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "지정" }));
    const dialog = screen.getByRole("dialog", { name: "답 담당 지정" });
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("'답변 필요' 상태의 답변 메일만");
    expect(screen.getByRole("dialog", { name: "답 담당 지정" })).toBeInTheDocument();   // 닫히지 않아 다시 고칠 수 있다
  });

  it("행사별로 거른다", async () => {
    const user = userEvent.setup();
    render(<AnswerAssignments rows={ROWS} role="head" />);
    await user.selectOptions(screen.getByLabelText("행사"), "E02");
    expect(screen.getByText("교육 비용은 얼마인가요 3?")).toBeInTheDocument();
    expect(screen.queryByText("교육 비용은 얼마인가요 1?")).not.toBeInTheDocument();
  });

  it("운영 매니저: 지정 버튼 없이 '답 쓰러 가기', 내 담당만 볼 수 있다", async () => {
    const user = userEvent.setup();
    render(<AnswerAssignments rows={ROWS} role="ops" />);
    expect(screen.queryByRole("button", { name: "담당 지정" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "답 쓰러 가기" })[0]).toHaveAttribute("href", expect.stringContaining("/drafts?tab=answer"));
    await user.click(screen.getByLabelText("내 담당만"));
    expect(screen.queryByText("교육 비용은 얼마인가요 2?")).not.toBeInTheDocument();    // 영업팀장 담당은 빠진다
    expect(screen.getByText("교육 비용은 얼마인가요 1?")).toBeInTheDocument();
  });

  it("영업팀장: 질문만 보이고 보낸 사람 칸이 없다", () => {
    const hidden = [row(2, { assigned: true, assignee_role: "sales", participant_id: undefined, name: undefined, company: undefined })];
    render(<AnswerAssignments rows={hidden} role="sales" />);
    expect(screen.getByText("교육 비용은 얼마인가요 2?")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "보낸 사람" })).not.toBeInTheDocument();
    expect(screen.getByText(/보낸 사람은 가려집니다/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /담당/ })).not.toBeInTheDocument();
  });

  it("영업팀장: 메일 초안으로 가지 않고 이 화면에서 바로 답을 쓴다", async () => {
    const user = userEvent.setup();
    actions.writeAnswer.mockResolvedValue({ ok: true, data: { id: 9 } });
    const hidden = [row(2, { assigned: true, assignee_role: "sales", participant_id: undefined, name: undefined, company: undefined })];
    render(<AnswerAssignments rows={hidden} role="sales" />);
    expect(screen.queryByRole("link", { name: "답 쓰러 가기" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "답 쓰기" }));
    const dialog = screen.getByRole("dialog", { name: "답 쓰기" });
    expect(within(dialog).getByRole("button", { name: "답 저장" })).toBeDisabled();       // 비어 있으면 저장 불가
    await user.type(within(dialog).getByLabelText("답"), "1인당 비용은 과정마다 다릅니다.");
    await user.click(within(dialog).getByRole("button", { name: "답 저장" }));
    expect(actions.writeAnswer).toHaveBeenCalledWith("교육 비용은 얼마인가요 2?", "E01", "1인당 비용은 과정마다 다릅니다.");
    await waitFor(() => expect(screen.getByText(/본부장이 승인하면/)).toBeInTheDocument());
    expect(screen.getByText("답 보냄 · 본부장 승인 대기")).toBeInTheDocument();
  });

  it("답이 필요한 질문이 없으면 안내한다", () => {
    render(<AnswerAssignments rows={[]} role="head" />);
    expect(screen.getByText("답이 필요한 질문이 없습니다.")).toBeInTheDocument();
  });
});
