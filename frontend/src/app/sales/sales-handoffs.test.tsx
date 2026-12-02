import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Handoff, Lead } from "@/lib/c/types";

import type { SalesData } from "./data";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const ok = <T,>(data: T) => ({ ok: true as const, data });
const actions = vi.hoisted(() => ({
  requestSalesTeam: vi.fn(),
  takeCandidate: vi.fn(),
  handOver: vi.fn(),
  fetchStatusHistory: vi.fn(),
}));
vi.mock("./actions", () => actions);

import { SalesHandoffs } from "./sales-handoffs";

const handoff = (id: number, o: Partial<Handoff> = {}): Handoff => ({
  id, participant_id: `p${id}`, event_id: "E01", lead_types: ["연락 희망"], priority: "2순위",
  due_date: "2026-10-05", status: "인계 대기", overdue: false, name: `참가자${id}`, company: "가상회사",
  job_title: "팀장", event_name: "세미나 A", question: null, interest: null,
  basis: ["설문 Q7 연락 희망 (FR-128)"], rules_version: "C-2026-12-02", status_changed_at: null, ...o,
});
const lead = (id: number, o: Partial<Lead> = {}): Lead => ({
  participant_id: `c${id}`, event_id: "E01", event_name: "세미나 A", name: `후보${id}`, company: "가상회사",
  job_title: "CEO", lead_types: ["임원 첫 참석"], priority: "5순위", rank: 5,
  basis: ["CEO · 첫 참석 (FR-132, 요구사항 밖 추가)"], ...o,
});
const data = (o: Partial<SalesData> = {}): SalesData => ({
  handoffs: [
    handoff(1),
    handoff(2, { status: "견적 요청", status_changed_at: "2026-10-02T10:00:00+09:00" }),
    handoff(3, { overdue: true, priority: "1순위", lead_types: ["직접 요청"] }),
    handoff(4, { status: "종료" }),
  ],
  candidates: [lead(1)],
  missing: [],
  followUps: [],
  inquiries: { total: 3, companies: 2, by_event: [{ event_id: "E01", event_name: "세미나 A", event_date: "2026-09-10", inquiries: 3, companies: 2 }], items: [] },
  ...o,
});

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("영업 인계 화면", () => {
  it("숫자 카드와 문의 실적을 보여 준다 (FR-139·143·145~147)", () => {
    render(<SalesHandoffs data={data()} role="ops" />);
    expect(screen.getByRole("group", { name: "인계 대기" })).toHaveTextContent("2건");
    expect(screen.getByRole("group", { name: "영업 진행 중" })).toHaveTextContent("1건");
    expect(screen.getByRole("group", { name: "기한 초과" })).toHaveTextContent("1건");
    expect(screen.getByRole("region", { name: "영업 문의 실적" })).toHaveTextContent("세미나 A 3");
  });

  it("매니저는 '영업팀 요청'을 붙이고, 종료된 건에는 버튼이 없다 (FR-214)", async () => {
    actions.requestSalesTeam.mockResolvedValue(ok(handoff(1, { status: "영업팀 요청" })));
    render(<SalesHandoffs data={data()} role="ops" />);
    const rows = screen.getAllByRole("row");
    expect(within(rows.find((r) => r.textContent?.includes("참가자4"))!).queryByText("영업팀 요청")).toBeNull();
    await userEvent.click(within(rows.find((r) => r.textContent?.includes("참가자1"))!).getByRole("button", { name: "영업팀 요청" }));
    await userEvent.type(screen.getByRole("textbox"), "연락 늦음");
    await userEvent.click(screen.getByRole("button", { name: "확인" }));
    expect(actions.requestSalesTeam).toHaveBeenCalledWith(1, "연락 늦음");
    expect(refresh).toHaveBeenCalled();
  });

  it("영업팀에는 '영업팀 요청'·인계 누락 탭이 없고, 후보를 맡는다", async () => {
    actions.takeCandidate.mockResolvedValue(ok(handoff(9)));
    render(<SalesHandoffs data={data({ missing: null })} role="sales" />);
    expect(screen.queryByRole("button", { name: "영업팀 요청" })).toBeNull();
    expect(screen.queryByRole("tab", { name: /인계 누락/ })).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: /영업 후보/ }));
    await userEvent.click(screen.getByRole("button", { name: "맡기" }));
    expect(actions.takeCandidate).toHaveBeenCalledWith("c1", "E01");
    expect(await screen.findByRole("status")).toHaveTextContent("후보1 님을 맡았습니다.");
  });

  it("매니저 판단으로 넘기기는 이유가 있어야 보낸다 (요구사항 밖 추가)", async () => {
    actions.handOver.mockResolvedValue({ ok: false, message: "이미 영업팀에 넘어간 고객입니다" });
    render(<SalesHandoffs data={data()} role="head" />);
    await userEvent.click(screen.getByRole("button", { name: "매니저 판단으로 넘기기" }));
    await userEvent.click(screen.getByRole("button", { name: "넘기기" }));
    const confirm = screen.getByRole("button", { name: "확인" });
    expect(confirm).toBeDisabled();
    await userEvent.type(screen.getByRole("textbox"), "도입 일정 질문");
    await userEvent.click(confirm);
    expect(actions.handOver).toHaveBeenCalledWith("c1", "E01", "도입 일정 질문");
    expect(await screen.findByRole("alert")).toHaveTextContent("이미 영업팀에 넘어간 고객입니다");
  });

  it("상태 이력을 연다 (FR-141)", async () => {
    actions.fetchStatusHistory.mockResolvedValue(ok([
      { from: "인계 대기", to: "견적 요청", note: null, follow_up_date: null, changed_by: "sales.park", changed_role: "sales", changed_at: "2026-10-02T10:00:00+09:00" },
    ]));
    render(<SalesHandoffs data={data()} role="ops" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("참가자2"))!;
    await userEvent.click(within(row).getByRole("button", { name: "이력" }));
    expect(await screen.findByRole("dialog", { name: "참가자2 님 상태 이력" })).toHaveTextContent("인계 대기 → 견적 요청");
  });
});
