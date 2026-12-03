import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { formatValue, pendingChanges, flatItems, type Criterion, type CriteriaPage } from "@/lib/c/criteria";

import type { CriteriaData } from "./data";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));

const actions = vi.hoisted(() => ({
  saveCriteria: vi.fn(),
  resetCriterion: vi.fn(),
  decideRequest: vi.fn(),
  fetchCriteriaHistory: vi.fn(),
}));
vi.mock("./actions", () => actions);

import { ContactCriteria } from "./contact-criteria";

const item = (key: string, over: Partial<Criterion> = {}): Criterion => ({
  key, label: key, type: "int", value: 7, default: 7, changed: false, fr: "FR-105", owner: "한지원", editable: true, note: "",
  min: 1, max: 30, source: null, updated_by: null, updated_at: null, applied: true, pending_requests: 0, ...over,
});
const bool = (key: string, label: string, over: Partial<Criterion> = {}) =>
  item(key, { label, type: "bool", value: true, default: true, min: null, max: null, ...over });
const ITEMS: Criterion[] = [
  bool("decliner_thank_you", "미동의자에게 감사 메일 허용", { editable: false, note: "참석자 전원에게 보냄" }),
  bool("decliner_materials", "미동의자에게 발표 자료 허용", { editable: false }),
  bool("decliner_survey", "미동의자에게 설문 허용", { editable: false }),
  bool("decliner_answer", "미동의자 질문 답변"),
  bool("exclude_absentees", "불참자 제외", { editable: false }),
  bool("hold_unconfirmed_consent", "동의 미확인 보류", { editable: false }),
  bool("recheck_before_send", "보내기 직전 재확인", { editable: false }),
  item("exec_titles", { label: "대표·임원 직함", type: "list", value: ["대표", "CEO"], default: ["대표", "CEO"], min: null, max: null }),
  item("handoff_due_days", { label: "바로 인계 기한 (행사일 + 영업일)", value: 4, default: 2, changed: true, min: 1, max: 5, note: "연락 희망·직접 요청·결정권자 재참석은 바로 넘기고, 이 기한까지 연락을 시작하지 않으면 놓친 고객" }),
];
const PAGE: CriteriaPage = {
  groups: [{ group: "전체", items: ITEMS }], applies_from: "", can_edit: true, can_request: false, pending_requests: 0,
};
const DATA = (over: Partial<CriteriaData> = {}): CriteriaData => ({
  page: PAGE,
  rules: [
    { kind: "thank_you", label: "감사 메일", who: "참석자 전원", attended: "참석", consent: "무관", note: "", reasons: ["불참", "이미 보냄"] },
    { kind: "answer", label: "답변 메일", who: "참석 + 수신 미동의 + 질문 있음", attended: "참석", consent: "미동의", note: "", reasons: ["불참", "현장에서 이미 답함"], holds: ["보류 · 영업팀에 넘어감"] },
  ],
  requests: null,
  ...over,
});

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("연락 기준 순수 함수", () => {
  it("고친 값 중 지금과 다른 것만 변경으로 센다", () => {
    const items = flatItems(PAGE);
    expect(pendingChanges(items, { handoff_due_days: 4, exec_titles: ["대표", "이사"] }).map((c) => c.item.key)).toEqual(["exec_titles"]);
    expect(pendingChanges(items, { exclude_absentees: false })).toEqual([]); // 고정 항목은 바뀌지 않는다
  });
  it("값을 사람이 읽는 말로", () => {
    expect(formatValue("bool", true)).toBe("켜짐");
    expect(formatValue("list", ["대표", "CEO"])).toBe("대표, CEO");
    expect(formatValue("int", 2, "handoff_due_days")).toBe("영업일 2일");
  });
});

describe("연락 기준 화면", () => {
  it("본부장: 카드·정책 토글·임원 직함·규칙 요약이 보이고, 고정 항목은 끌 수 없다", () => {
    render(<ContactCriteria data={DATA()} role="head" />);
    expect(screen.getByRole("heading", { name: "연락 기준" })).toBeInTheDocument();
    for (const t of ["수신 동의 정책", "임원 직함 범위", "영업 인계", "후속 규칙 요약"]) {
      expect(screen.getByRole("heading", { name: t })).toBeInTheDocument();
    }
    expect(screen.getByRole("switch", { name: "불참자 제외" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "미동의자 질문 답변" })).toBeEnabled();
    expect(screen.queryByText(/김선화 요구사항이라 이 화면에서 바꾸지 않고/)).not.toBeInTheDocument(); // 안내 문구는 뺐다 (12-03)
    expect(screen.queryByText(/본부장만 바꿀 수 있습니다/)).not.toBeInTheDocument();
    expect(screen.getAllByText("정책 고정").length).toBeGreaterThan(0);
    expect(screen.queryByText("연결 전")).not.toBeInTheDocument(); // 개발용 표시는 화면에 없다
    expect(screen.queryByText("준비 중")).not.toBeInTheDocument(); // 바꿀 수 있는 항목은 모두 실제로 적용된다
    expect(screen.queryByText(/FR-\d/)).not.toBeInTheDocument(); // 요구사항 번호는 화면에 찍지 않는다
    expect(screen.getByRole("button", { name: /^저장/ })).toBeDisabled(); // 바꾼 게 없으면 저장 불가
  });

  it("아직 메일 규칙에 반영되지 않은 항목은 '준비 중'으로 막고 변경으로 세지 않는다", () => {
    const items = ITEMS.map((i) => (i.key === "decliner_answer" ? { ...i, applied: false } : i));
    render(<ContactCriteria data={DATA({ page: { ...PAGE, groups: [{ group: "전체", items }] } })} role="head" />);
    expect(screen.getByRole("switch", { name: "미동의자 질문 답변" })).toBeDisabled();
    expect(screen.getByText("준비 중")).toHaveAttribute("title", "아직 메일 규칙에 반영되지 않아 바꿀 수 없습니다");
    expect(pendingChanges(items, { decliner_answer: false })).toEqual([]);
  });

  it("발송 제외 사유 9개와 뜻, 쓰는 메일 종류를 보여 준다 (FR-106)", () => {
    render(<ContactCriteria data={DATA()} role="ops" />);
    const box = screen.getByRole("region", { name: "발송 제외 사유" });
    expect(within(box).getAllByRole("row")).toHaveLength(10); // 머리글 + 9개
    const onSite = within(box).getByRole("row", { name: /현장에서 이미 답함/ });
    expect(within(onSite).getByText("답변 메일")).toBeInTheDocument();
    expect(within(onSite).queryByText("감사 메일")).not.toBeInTheDocument();
    expect(within(box).getByRole("row", { name: /불참/ })).toHaveTextContent("감사 메일, 답변 메일");
    expect(within(box).getByRole("row", { name: /영업팀에 넘어감/ })).toHaveTextContent("답변 메일 (보류)"); // 제외가 아니라 보류
  });

  it("값을 고치면 이유를 받고 저장한다 → 완료 창", async () => {
    const user = userEvent.setup();
    actions.saveCriteria.mockResolvedValue({ ok: true, data: { mode: "applied", done: ["바로 인계 기한 (행사일 + 영업일)"], failed: [] } });
    render(<ContactCriteria data={DATA()} role="head" />);
    const days = screen.getByRole("spinbutton", { name: /바로 인계 기한/ });
    await user.clear(days);
    await user.type(days, "5");
    await user.click(screen.getByRole("button", { name: /^저장 \(1\)/ }));
    const dialog = screen.getByRole("dialog", { name: "연락 기준 저장" });
    expect(within(dialog).getByText(/영업일 4일 → 영업일 5일/)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "저장" })).toBeDisabled(); // 이유 필수
    await user.type(within(dialog).getByLabelText(/바꾸는 이유/), "영업팀 요청");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));
    await waitFor(() => expect(actions.saveCriteria).toHaveBeenCalledWith(
      [{ key: "handoff_due_days", label: "바로 인계 기한 (행사일 + 영업일)", value: 5 }], "영업팀 요청"));
    expect(await screen.findByRole("dialog", { name: "저장되었습니다" })).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
  });

  it("일부만 실패하면 어떤 항목이 왜 안 됐는지 보여 주고 그 값은 화면에 남긴다", async () => {
    const user = userEvent.setup();
    actions.saveCriteria.mockResolvedValue({ ok: true, data: { mode: "applied", done: [], failed: [{ key: "handoff_due_days", label: "바로 인계 기한 (행사일 + 영업일)", message: "1~5 사이여야 합니다" }] } });
    render(<ContactCriteria data={DATA()} role="head" />);
    const days = screen.getByRole("spinbutton", { name: /바로 인계 기한/ });
    await user.clear(days);
    await user.type(days, "99");
    await user.click(screen.getByRole("button", { name: /^저장/ }));
    await user.type(screen.getByLabelText(/바꾸는 이유/), "x");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "저장" }));
    expect(await screen.findByText(/1~5 사이여야 합니다/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "확인" }));
    expect(screen.getByRole("spinbutton", { name: /바로 인계 기한/ })).toHaveValue(99);
  });

  it("임원 직함을 추가·삭제하고 스위치를 켜고 끌 수 있다", async () => {
    const user = userEvent.setup();
    render(<ContactCriteria data={DATA()} role="head" />);
    await user.type(screen.getByLabelText("추가할 직함"), "이사{Enter}");
    expect(screen.getByText("이사")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "CEO 빼기" }));
    expect(screen.queryByText("CEO")).not.toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: "미동의자 질문 답변" }));
    expect(screen.getByRole("switch", { name: "미동의자 질문 답변" })).toHaveAttribute("aria-checked", "false");
    expect(screen.getByRole("button", { name: /^저장 \(2\)/ })).toBeEnabled();
  });

  it("바뀐 항목은 처음 값으로 되돌릴 수 있다 (이유 필수)", async () => {
    const user = userEvent.setup();
    actions.resetCriterion.mockResolvedValue({ ok: true, data: {} });
    render(<ContactCriteria data={DATA()} role="head" />);
    await user.click(screen.getByRole("button", { name: "바로 인계 기한 (행사일 + 영업일) 처음 값으로" }));
    const dialog = screen.getByRole("dialog", { name: "처음 값으로 되돌리기" });
    await user.type(within(dialog).getByLabelText(/바꾸는 이유/), "원복");
    await user.click(within(dialog).getByRole("button", { name: "되돌리기" }));
    await waitFor(() => expect(actions.resetCriterion).toHaveBeenCalledWith("handoff_due_days", "원복"));
  });

  it("운영 매니저: 보기 + 변경 요청 (저장 대신 요청)", async () => {
    const user = userEvent.setup();
    actions.saveCriteria.mockResolvedValue({ ok: true, data: { mode: "requested", done: ["바로 인계 기한 (행사일 + 영업일)"], failed: [] } });
    render(<ContactCriteria data={DATA()} role="ops" />);
    expect(screen.queryByRole("button", { name: "바로 인계 기한 (행사일 + 영업일) 처음 값으로" })).not.toBeInTheDocument(); // 되돌리기는 본부장만
    const v = screen.getByRole("spinbutton", { name: /바로 인계 기한/ });
    await user.clear(v);
    await user.type(v, "2");
    await user.click(screen.getByRole("button", { name: /^변경 요청 \(1\)/ }));
    await user.type(screen.getByLabelText(/바꾸는 이유/), "업무량");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "요청 보내기" }));
    expect(await screen.findByRole("dialog", { name: "변경 요청을 보냈습니다" })).toBeInTheDocument();
  });

  it("본부장은 매니저 변경 요청을 적용·반려한다", async () => {
    const user = userEvent.setup();
    actions.decideRequest.mockResolvedValue({ ok: true, data: {} });
    const req = { id: 4, key: "exec_titles", label: "대표·임원 직함", current_value: ["대표", "상무"], proposed_value: ["대표", "이사"], reason: "이사도 결정권자", requested_by: "web.ops", requested_by_name: "이운영", status: "pending" as const, decided_by: null, decided_by_name: null, decision_note: null, created_at: "2026-12-03T00:30:00+00:00", decided_at: null };
    render(<ContactCriteria data={DATA({ requests: { pending_count: 1, requests: [req] } })} role="head" />);
    const box = screen.getByRole("region", { name: "변경 요청" });
    // 판단 정보: 지금 값 → 새 값, 요청한 사람(이름)과 시각, 이유
    expect(within(box).getByText("대표, 상무")).toBeInTheDocument();
    expect(within(box).getByText("대표, 이사")).toBeInTheDocument();
    expect(within(box).getByText("요청 이운영 · 12월 3일 09:30")).toBeInTheDocument();
    expect(within(box).getByText(/이사도 결정권자/)).toBeInTheDocument();
    await user.click(within(box).getByRole("button", { name: "적용" }));
    await waitFor(() => expect(actions.decideRequest).toHaveBeenCalledWith(4, true, ""));
    // 반려는 바로 처리하지 않고 이유를 받는다
    actions.decideRequest.mockClear();
    // 적용 처리 중에는 버튼이 잠기므로 풀릴 때까지 기다린다
    await waitFor(() => expect(within(box).getByRole("button", { name: "반려" })).toBeEnabled());
    await user.click(within(box).getByRole("button", { name: "반려" }));
    const dialog = await screen.findByRole("dialog", { name: "변경 요청 반려" });
    expect(actions.decideRequest).not.toHaveBeenCalled();
    const submit = within(dialog).getByRole("button", { name: "반려" });
    expect(submit).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/반려 이유/), "이사는 결정권자가 아닙니다");
    await user.click(submit);
    await waitFor(() => expect(actions.decideRequest).toHaveBeenCalledWith(4, false, "이사는 결정권자가 아닙니다"));
  });

  it("매니저는 내 변경 요청의 결과와 반려 이유를 본다", () => {
    const base = { key: "exec_titles", label: "대표·임원 직함", current_value: null, reason: "이사도 결정권자", requested_by: "web.ops", requested_by_name: "이운영", created_at: "2026-12-02T01:00:00+00:00" };
    const mine = [
      { ...base, id: 7, proposed_value: ["대표"], status: "rejected" as const, decided_by: "web.head", decided_by_name: "김본부", decision_note: "지금 범위를 유지합니다", decided_at: "2026-12-03T02:00:00+00:00" },
      { ...base, id: 8, proposed_value: ["대표", "이사"], status: "pending" as const, decided_by: null, decided_by_name: null, decision_note: null, decided_at: null },
    ];
    render(<ContactCriteria data={DATA({ mine: { pending_count: 1, requests: mine } })} role="ops" />);
    const box = screen.getByRole("region", { name: "내 변경 요청" });
    expect(box.id).toBe("my-requests");                                  // 상단 알림이 여기로 온다
    expect(within(box).getByText("반려")).toBeInTheDocument();
    expect(within(box).getByText("대기")).toBeInTheDocument();
    expect(within(box).getByText(/반려 이유: 지금 범위를 유지합니다/)).toBeInTheDocument();
    expect(within(box).getByText(/김본부 님이 12월 3일 11:00에 반려/)).toBeInTheDocument();
    // 값을 바꾸기 전에는 버튼이 왜 꺼져 있는지 안내한다
    expect(screen.getByRole("button", { name: /^변경 요청/ })).toBeDisabled();
    expect(screen.getByText("아래에서 값을 바꾸면 변경 요청을 보낼 수 있습니다.")).toBeInTheDocument();
  });

  it("변경 이력 창에 이전·새 값, 누가, 이유가 나온다", async () => {
    const user = userEvent.setup();
    actions.fetchCriteriaHistory.mockResolvedValue({ ok: true, data: [
      { id: 1, key: "handoff_due_days", label: "바로 인계 기한 (행사일 + 영업일)", action: "change", old_value: 2, new_value: 4, reason: "영업팀 요청", actor: "web.head", actor_role: "head", requested_by: null, changed_at: "2026-12-02T14:05:00+09:00" },
    ] });
    render(<ContactCriteria data={DATA()} role="head" />);
    await user.click(screen.getByRole("button", { name: "변경 이력" }));
    const dialog = await screen.findByRole("dialog", { name: "변경 이력" });
    expect(within(dialog).getByText("2 → 4")).toBeInTheDocument();
    expect(within(dialog).getByText("영업팀 요청")).toBeInTheDocument();
    expect(within(dialog).getByText("web.head")).toBeInTheDocument();
  });
});
