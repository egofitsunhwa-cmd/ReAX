import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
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
  fetchHandoffDetail: vi.fn(),
  addResult: vi.fn(),
  requestSalesTeamMany: vi.fn(),
  takeCandidates: vi.fn(),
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

  it("상세에서 전달 묶음·연락 결과·상태 이력을 본다 (FR-138·141·144)", async () => {
    actions.fetchHandoffDetail.mockResolvedValue(ok({
      handoff: { ...handoff(2), packet: {
        참가자: { 회사: "가상회사", 직함: "팀장" },
        행사: { 행사명: "세미나 A", 개최일: "2026-09-10", "이전 참석": ["웨비나 D"] },
        질문: "도입 비용은?", 답변: { 작성: "ops.lee", 내용: "견적서로 안내", "현장 답변": null },
        "과거 연락": [{ source: "현장 메모", contacted_at: "2026-09-10", memo: "견적 요청" }],
        "인계 근거": ["과거 연락: 견적 요청 (FR-127)"],
      } },
      results: [{ id: 1, outcome: "견적 요청", status_after: "견적 요청", contacted_at: "2026-10-02", recorded_by: "sales.park", recorded_at: "2026-10-02T10:00:00+09:00" }],
      history: [{ from: "인계 대기", to: "견적 요청", note: null, follow_up_date: null, changed_by: "sales.park", changed_role: "sales", changed_at: "2026-10-02T10:00:00+09:00" }],
    }));
    render(<SalesHandoffs data={data()} role="ops" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("참가자2"))!;
    await userEvent.click(within(row).getByRole("button", { name: "상세" }));
    const dialog = await screen.findByRole("dialog", { name: "참가자2 님 인계 상세" });
    expect(dialog).toHaveTextContent("이번 포함 2회");
    expect(dialog).toHaveTextContent("도입 비용은?");
    expect(dialog).toHaveTextContent("견적 요청 → 견적 요청 · sales.park");
    expect(dialog).toHaveTextContent("인계 대기 → 견적 요청");
  });

  it("참가자 상세에서 들어오면 넘기기 창이 바로 열린다 (매니저 판단)", () => {
    render(<SalesHandoffs data={data()} role="ops" initialHandOver={lead(7, { name: "홍길동" })} />);
    expect(screen.getByRole("dialog", { name: "홍길동 님을 영업팀에 넘기기" })).toBeInTheDocument();
  });

  it("영업팀이면 참가자 상세에서 들어와도 넘기기 창을 열지 않는다", () => {
    render(<SalesHandoffs data={data()} role="sales" initialHandOver={lead(7)} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("영업팀장은 줄마다 '결과 입력'을 누르고, 고른 결과에 따라 바뀔 상태를 본 뒤 저장한다 (FR-140·141)", async () => {
    actions.addResult.mockResolvedValue(ok({ id: 1, status_after: "견적 요청" }));
    render(<SalesHandoffs data={data({ missing: null })} role="sales" />);
    const rows = screen.getAllByRole("row");
    expect(within(rows.find((r) => r.textContent?.includes("참가자4"))!).queryByRole("button", { name: "결과 입력" })).toBeNull();
    await userEvent.click(within(rows.find((r) => r.textContent?.includes("참가자1"))!).getByRole("button", { name: "결과 입력" }));
    const dialog = screen.getByRole("dialog", { name: "참가자1 님 연락 결과 입력" });
    const save = within(dialog).getByRole("button", { name: "저장" });
    expect(save).toBeDisabled();
    await userEvent.click(within(dialog).getByRole("radio", { name: "견적 요청" }));
    expect(within(dialog).getByRole("status")).toHaveTextContent("인계 대기 → 견적 요청 · 영업 문의 실적에 1건 기록");
    await userEvent.type(within(dialog).getByRole("textbox"), "견적서 요청");
    await userEvent.click(save);
    expect(actions.addResult).toHaveBeenCalledWith(1, expect.objectContaining({ outcome: "견적 요청", method: "전화", memo: "견적서 요청" }));
    expect(actions.addResult.mock.calls[0][1]).not.toHaveProperty("follow_up_date");
    expect(await screen.findByText("참가자1 님 연락 결과를 저장했습니다. 상태: 견적 요청")).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
  });

  it("진행 안 함은 종료 이유, 다음 분기 재연락은 다시 연락할 날이 있어야 저장된다 (FR-141)", async () => {
    render(<SalesHandoffs data={data({ missing: null })} role="sales" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("참가자1"))!;
    await userEvent.click(within(row).getByRole("button", { name: "결과 입력" }));
    const dialog = screen.getByRole("dialog");
    const save = within(dialog).getByRole("button", { name: "저장" });
    await userEvent.click(within(dialog).getByRole("radio", { name: "진행 안 함" }));
    expect(within(dialog).getByText("종료하는 이유를 적어 주십시오")).toBeInTheDocument();
    expect(save).toBeDisabled();
    await userEvent.type(within(dialog).getByRole("textbox"), "예산 없음");
    expect(save).toBeEnabled();
    await userEvent.click(within(dialog).getByRole("radio", { name: "다음 분기 재연락" }));
    expect(within(dialog).getByText("다시 연락할 날을 적어 주십시오")).toBeInTheDocument();
    expect(save).toBeDisabled();
  });

  it("매니저·본부장에게는 '결과 입력'이 없다 (FR-176, 권한정책 v0.9 §5.3)", () => {
    render(<SalesHandoffs data={data()} role="head" />);
    expect(screen.queryByRole("button", { name: "결과 입력" })).toBeNull();
  });

  it("다시 연락할 날은 실제 오늘이 아니라 '연락한 날'을 기준으로 막는다 (시연 기준일 10-01에도 저장)", async () => {
    render(<SalesHandoffs data={data({ missing: null })} role="sales" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("참가자1"))!;
    await userEvent.click(within(row).getByRole("button", { name: "결과 입력" }));
    const dialog = screen.getByRole("dialog");
    const save = within(dialog).getByRole("button", { name: "저장" });
    await userEvent.click(within(dialog).getByRole("radio", { name: "다음 분기 재연락" }));
    const [contacted, followUp] = Array.from(dialog.querySelectorAll<HTMLInputElement>('input[type="date"]'));
    fireEvent.change(contacted, { target: { value: "2026-09-30" } });
    fireEvent.change(followUp, { target: { value: "2026-10-01" } });
    expect(followUp.min).toBe("2026-09-30");
    expect(save).toBeEnabled();
    fireEvent.change(followUp, { target: { value: "2026-09-29" } });
    expect(within(dialog).getByText("다시 연락할 날은 연락한 날이나 그 뒤여야 합니다")).toBeInTheDocument();
    expect(save).toBeDisabled();
  });

  it("결과 입력의 '연락한 날' 기본값은 서버 기준일이다 (시연 기준일과 맞춤)", async () => {
    render(<SalesHandoffs data={data({ missing: null, today: "2026-10-01" })} role="sales" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("참가자1"))!;
    await userEvent.click(within(row).getByRole("button", { name: "결과 입력" }));
    const [contacted] = Array.from(screen.getByRole("dialog").querySelectorAll<HTMLInputElement>('input[type="date"]'));
    expect(contacted.value).toBe("2026-10-01");
  });

  it("목록 이름을 누르면 참가자 상세로 간다 (인계·후보 모두)", async () => {
    render(<SalesHandoffs data={data()} role="ops" />);
    expect(screen.getByRole("link", { name: "참가자1" })).toHaveAttribute("href", "/participants/p1");
    await userEvent.click(screen.getByRole("tab", { name: /영업 후보/ }));
    expect(screen.getByRole("link", { name: "후보1" })).toHaveAttribute("href", "/participants/c1");
  });

  it("인계 상세 창에 참가자 상세·이 행사 메일로 가는 링크가 있다", async () => {
    actions.fetchHandoffDetail.mockResolvedValue(ok({ handoff: { ...handoff(2), packet: {} }, results: [], history: [] }));
    render(<SalesHandoffs data={data()} role="ops" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("참가자2"))!;
    await userEvent.click(within(row).getByRole("button", { name: "상세" }));
    const dialog = await screen.findByRole("dialog", { name: "참가자2 님 인계 상세" });
    expect(within(dialog).getByRole("link", { name: "참가자 상세 열기 →" })).toHaveAttribute("href", "/participants/p2");
    expect(within(dialog).getByRole("link", { name: "이 행사 메일 보기 →" })).toHaveAttribute("href", "/drafts?event=E01");
  });

  it("?tab=followups 로 들어오면 그 탭이 열린다 (참가자 focus 보다 먼저)", () => {
    render(<SalesHandoffs data={data()} role="sales" initialTab="followups" focus={{ participantId: "c1", name: "후보1" }} />);
    expect(screen.getByRole("tab", { name: /다시 연락할 날/ })).toHaveAttribute("aria-selected", "true");
  });

  it("이미 이 화면에 있을 때 ?tab= 만 바뀌어도 그 탭으로 옮기고, 영업팀장에게 없는 '인계 누락'은 인계 목록으로 연다", () => {
    const d = data();
    const { rerender } = render(<SalesHandoffs data={d} role="ops" />);
    expect(screen.getByRole("tab", { name: /인계 목록/ })).toHaveAttribute("aria-selected", "true");
    rerender(<SalesHandoffs data={d} role="ops" initialTab="followups" />);
    expect(screen.getByRole("tab", { name: /다시 연락할 날/ })).toHaveAttribute("aria-selected", "true");
    cleanup();
    render(<SalesHandoffs data={data({ missing: null })} role="sales" initialTab="missing" />);
    expect(screen.getByRole("tab", { name: /인계 목록/ })).toHaveAttribute("aria-selected", "true");
  });

  it("매니저는 체크박스로 여러 건을 골라 한 번에 '영업팀 요청'을 붙인다 (인계 대기 건만 고를 수 있음)", async () => {
    actions.requestSalesTeamMany.mockResolvedValue(ok({ done: 2, failed: [] }));
    render(<SalesHandoffs data={data()} role="ops" />);
    expect(screen.getByRole("checkbox", { name: "참가자4 고르기" })).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: "참가자2 고르기" })).toBeDisabled(); // 영업팀이 진행 중 (견적 요청)
    await userEvent.click(screen.getByRole("checkbox", { name: "모두 고르기" }));
    const bar = screen.getByRole("region", { name: "고른 건 한 번에" });
    expect(bar).toHaveTextContent("2건 고름");
    await userEvent.click(within(bar).getByRole("button", { name: "고른 2건 영업팀 요청" }));
    await userEvent.type(screen.getByRole("textbox"), "연락 늦음");
    await userEvent.click(screen.getByRole("button", { name: "확인" }));
    expect(actions.requestSalesTeamMany).toHaveBeenCalledWith([1, 3], "연락 늦음");
    expect(await screen.findByRole("status")).toHaveTextContent("2건 영업팀에 요청했습니다.");
    expect(screen.queryByRole("region", { name: "고른 건 한 번에" })).toBeNull();
  });

  it("영업팀장은 영업 후보를 골라 한 번에 맡고, 실패한 건은 알려 준다", async () => {
    actions.takeCandidates.mockResolvedValue(ok({ done: 1, failed: ["이미 영업팀에 넘어간 고객입니다"] }));
    render(<SalesHandoffs data={data({ missing: null, candidates: [lead(1), lead(2)] })} role="sales" />);
    expect(screen.queryByRole("checkbox", { name: "모두 고르기" })).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: /영업 후보/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: "모두 고르기" }));
    await userEvent.click(screen.getByRole("button", { name: "고른 2명 맡기" }));
    expect(actions.takeCandidates).toHaveBeenCalledWith([
      { participantId: "c1", eventId: "E01" },
      { participantId: "c2", eventId: "E01" },
    ]);
    expect(await screen.findByRole("alert")).toHaveTextContent("1건 맡았습니다, 1건 실패: 이미 영업팀에 넘어간 고객입니다");
  });

  it("'모두 고르기'는 검색으로 거른, 화면에 보이는 줄만 고른다", async () => {
    actions.requestSalesTeamMany.mockResolvedValue(ok({ done: 1, failed: [] }));
    const d = data({ handoffs: [handoff(1), handoff(2, { company: "다른회사" }), handoff(3)] });
    render(<SalesHandoffs data={d} role="ops" />);
    await userEvent.type(screen.getByRole("searchbox", { name: "영업 인계 검색" }), "다른");
    await userEvent.click(screen.getByRole("checkbox", { name: "모두 고르기" }));
    await userEvent.click(screen.getByRole("button", { name: "고른 1건 영업팀 요청" }));
    await userEvent.click(screen.getByRole("button", { name: "확인" }));
    expect(actions.requestSalesTeamMany).toHaveBeenCalledWith([2], "");
  });

  it("고른 뒤 새로고침으로 '종료'가 된 줄은 체크가 남아 있어도 일괄 요청에서 빠진다", async () => {
    actions.requestSalesTeamMany.mockResolvedValue(ok({ done: 1, failed: [] }));
    const d = data({ handoffs: [handoff(1), handoff(2)] });
    const { rerender } = render(<SalesHandoffs data={d} role="ops" />);
    await userEvent.click(screen.getByRole("checkbox", { name: "참가자1 고르기" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "참가자2 고르기" }));
    expect(screen.getByRole("region", { name: "고른 건 한 번에" })).toHaveTextContent("2건 고름");
    rerender(<SalesHandoffs data={{ ...d, handoffs: [handoff(1, { status: "종료" }), handoff(2)] }} role="ops" />);
    const bar = screen.getByRole("region", { name: "고른 건 한 번에" });
    expect(bar).toHaveTextContent("1건 고름");
    await userEvent.click(within(bar).getByRole("button", { name: "고른 1건 영업팀 요청" }));
    await userEvent.click(screen.getByRole("button", { name: "확인" }));
    expect(actions.requestSalesTeamMany).toHaveBeenCalledWith([2], "");
  });

  it("행사·상태로 거르고, 숫자 카드를 누르면 그 상태만 본다 (이름 검색칸과 함께)", async () => {
    const d = data({
      handoffs: [
        handoff(1),
        handoff(2, { status: "견적 요청", event_name: "세미나 B", company: "다른회사" }),
        handoff(3, { overdue: true, overdue_days: 12, priority: "1순위", lead_types: ["직접 요청"] }),
        handoff(4, { status: "종료" }),
      ],
    });
    render(<SalesHandoffs data={d} role="ops" />);
    const names = () => screen.getAllByRole("row").slice(1).map((r) => r.textContent?.match(/참가자\d/)?.[0]);
    expect(screen.getByText("10.05 · 12일 초과")).toBeInTheDocument();
    await userEvent.click(within(screen.getByRole("group", { name: "기한 초과" })).getByRole("button"));
    expect(names()).toEqual(["참가자3"]);
    await userEvent.click(within(screen.getByRole("group", { name: "기한 초과" })).getByRole("button"));
    expect(names()).toHaveLength(4);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "행사" }), "세미나 B");
    expect(names()).toEqual(["참가자2"]);
    await userEvent.type(screen.getByRole("searchbox", { name: "영업 인계 검색" }), "가상");
    expect(screen.getByText("인계된 고객이 없습니다.")).toBeInTheDocument();                     // 행사 B + '가상' 검색 → 없음
    await userEvent.click(screen.getByRole("button", { name: "거르기 풀기" }));
    expect(names()).toHaveLength(3);                                         // 검색칸 '가상'은 그대로
  });
});

describe("상단 알림에서 ?view= 로 들어오기 (12-03 마무리)", () => {
  const rows = () =>
    data({
      handoffs: [
        handoff(1),
        handoff(2, { status: "영업팀 요청" }),
        handoff(3, { status: "연락 완료", result_new: true }),
      ],
    });
  const names = () => screen.getAllByRole("row").slice(1).map((r) => r.textContent ?? "");

  it("영업팀장: '영업팀 요청' 알림을 누르면 그 건만 보인다", () => {
    render(<SalesHandoffs data={rows()} role="sales" initialView="영업팀 요청" />);
    const shown = names();
    expect(shown.some((t) => t.includes("참가자2"))).toBe(true);
    expect(shown.some((t) => t.includes("참가자1") || t.includes("참가자3"))).toBe(false);
  });

  it("매니저: '영업 결과 도착' 알림을 누르면 최근 결과가 들어온 건만 보이고, 화면에 있는 중에 바뀌어도 따라간다", () => {
    const { rerender } = render(<SalesHandoffs data={rows()} role="ops" />);
    expect(names().length).toBe(3);
    rerender(<SalesHandoffs data={rows()} role="ops" initialView="결과 도착" />);
    const shown = names();
    expect(shown.length).toBe(1);
    expect(shown[0]).toContain("참가자3");
  });
});

describe("'영업팀 요청'은 인계 대기 건에만 (플로우 점검 12-03)", () => {
  it("매니저: 영업팀이 진행 중인 건에는 '영업팀 요청' 버튼도, 고르기 칸도 없다", () => {
    render(
      <SalesHandoffs
        role="ops"
        data={data({ handoffs: [handoff(1), handoff(2, { overdue: true }), handoff(3, { status: "미팅 확정" }), handoff(4, { status: "연락 완료" })] })}
      />,
    );
    const row = (n: string) => screen.getAllByRole("row").find((r) => r.textContent?.includes(n))!;
    for (const n of ["참가자1", "참가자2"]) {
      expect(within(row(n)).queryByRole("button", { name: "영업팀 요청" })).not.toBeNull();
    }
    for (const n of ["참가자3", "참가자4"]) {
      expect(within(row(n)).queryByRole("button", { name: "영업팀 요청" })).toBeNull();
      expect((within(row(n)).getByRole("checkbox") as HTMLInputElement).disabled).toBe(true);
    }
  });
});

describe("영업팀장 플로우 점검 (12-03)", () => {
  const fu = (id: number, date: string, due: boolean) => ({ ...handoff(id, { status: "연락 완료" as const }), follow_up_date: date, due });

  it("'다시 연락할 날' 탭은 오늘까지와 예정을 나눠 보여 준다 (08)", async () => {
    render(<SalesHandoffs data={data({ missing: null, today: "2026-10-01", followUps: [fu(5, "2026-10-01", true), fu(6, "2026-10-08", false)] })} role="sales" />);
    const tab = screen.getByRole("tab", { name: /다시 연락할 날/ });
    expect(tab).toHaveTextContent("1");                                         // 알림 '다시 연락 필요'와 같은 수
    await userEvent.click(tab);
    expect(screen.getByRole("region", { name: "다시 연락할 날 오늘까지" })).toHaveTextContent("참가자5");
    const later = screen.getByRole("region", { name: "다시 연락할 날 예정" });
    expect(later).toHaveTextContent("참가자6");
    expect(later).toHaveTextContent("10.08");
  });

  it("목록 기한 칸에 다시 연락할 날을 보이고, 같은 사람의 다른 행사 건을 알려 준다 (05·08)", () => {
    const d = data({
      missing: null,
      handoffs: [
        handoff(1, { status: "보류", next_contact: "2026-10-20" }),
        handoff(7, { participant_id: "p1", event_id: "E02", event_name: "세미나 B", status: "종료", status_changed_at: "2026-10-01T09:00:00+09:00" }),
      ],
      candidates: [lead(1, { participant_id: "p1", event_name: "세미나 C" })],
    });
    render(<SalesHandoffs data={d} role="sales" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("세미나 A"))!;
    expect(row).toHaveTextContent("다시 연락 10.20");
    expect(row).toHaveTextContent("다른 행사 건: 세미나 B 종료 10.01");
  });

  it("영업 후보에 이미 인계된 사람은 표시한다 (05)", async () => {
    const d = data({ missing: null, candidates: [lead(1, { participant_id: "p2" })] });
    render(<SalesHandoffs data={d} role="sales" />);
    await userEvent.click(screen.getByRole("tab", { name: /영업 후보/ }));
    expect(screen.getAllByRole("row").find((r) => r.textContent?.includes("후보1"))).toHaveTextContent("이미 인계됨: 세미나 A 견적 요청");
  });

  it("'영업팀 요청'은 진행 중에 섞지 않고 따로 센다 (14·15)", () => {
    const d = data({ handoffs: [handoff(1, { status: "영업팀 요청" }), handoff(2, { status: "견적 요청" })] });
    render(<SalesHandoffs data={d} role="sales" />);
    expect(screen.getByRole("group", { name: "영업팀 요청" })).toHaveTextContent("1건");
    expect(screen.getByRole("group", { name: "영업 진행 중" })).toHaveTextContent("1건");
  });

  it("영업팀장 상세: 연락처를 맨 위에 보이고, 들어갈 수 없는 메일 화면 링크는 없다 (03·10)", async () => {
    actions.fetchHandoffDetail.mockResolvedValue(ok({
      handoff: { ...handoff(2), packet: { 참가자: { 이메일: "kim@example.com" }, 설문: { "도입 검토": "yes", "연락 희망": true } } },
      results: [],
      history: [],
    }));
    render(<SalesHandoffs data={data({ missing: null })} role="sales" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("참가자2"))!;
    await userEvent.click(within(row).getByRole("button", { name: "상세" }));
    const dialog = await screen.findByRole("dialog", { name: "참가자2 님 인계 상세" });
    expect(dialog).toHaveTextContent("kim@example.com");
    expect(dialog).toHaveTextContent("연락처 없음 · 행사 명단에 전화번호가 없습니다");
    expect(dialog).toHaveTextContent("도입 검토 예");                            // yes 그대로 나오지 않게
    expect(within(dialog).queryByRole("link", { name: "이 행사 메일 보기 →" })).toBeNull();
  });

  it("회신 없음은 다시 연락할 날이 있어야 저장되고, 견적 요청은 다음 할 일 날짜를 고를 수 있다 (06)", async () => {
    actions.addResult.mockResolvedValue(ok({ id: 1, status_after: "연락 완료" }));
    render(<SalesHandoffs data={data({ missing: null, today: "2026-10-01" })} role="sales" />);
    const row = screen.getAllByRole("row").find((r) => r.textContent?.includes("참가자1"))!;
    await userEvent.click(within(row).getByRole("button", { name: "결과 입력" }));
    const dialog = screen.getByRole("dialog");
    const save = within(dialog).getByRole("button", { name: "저장" });
    await userEvent.click(within(dialog).getByRole("radio", { name: "견적 요청" }));
    expect(within(dialog).getByText("다음 할 일 날짜 (선택)")).toBeInTheDocument();
    expect(save).toBeEnabled();
    await userEvent.click(within(dialog).getByRole("radio", { name: "회신 없음" }));
    expect(within(dialog).getByText("다시 연락할 날 (필수)")).toBeInTheDocument();
    expect(save).toBeDisabled();
    const [, followUp] = Array.from(dialog.querySelectorAll<HTMLInputElement>('input[type="date"]'));
    fireEvent.change(followUp, { target: { value: "2026-10-06" } });
    await userEvent.click(save);
    expect(actions.addResult).toHaveBeenCalledWith(1, expect.objectContaining({ outcome: "회신 없음", follow_up_date: "2026-10-06" }));
  });
});
