import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Draft, InterestRecord, PolicyReport, ThankYouMonitor } from "@/lib/b/types";

import type { DraftsData } from "./data";

const refresh = vi.fn();
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));

const ok = <T,>(data: T) => ({ ok: true as const, data });
const actions = vi.hoisted(() => ({
  fetchPreview: vi.fn(),
  fetchInterest: vi.fn(),
  saveDraft: vi.fn(),
  regenerateDraft: vi.fn(),
  approveDraft: vi.fn(),
  generateDrafts: vi.fn(),
  setMaterialsApproval: vi.fn(),
  approveThankYou: vi.fn(),
  virtualSend: vi.fn(),
  setAutoSend: vi.fn(),
  runAutoSend: vi.fn(),
}));
vi.mock("./actions", () => actions);

import { MailDrafts } from "./mail-drafts";

const policy = (violations: PolicyReport["violations"] = []): PolicyReport => ({
  passed: !violations.some((v) => v.severity === "error"),
  errors: violations.filter((v) => v.severity === "error").length,
  warnings: violations.filter((v) => v.severity === "warn").length,
  violations,
});
const draft = (id: number, over: Partial<Draft> = {}): Draft => ({
  id, kind: "thank_you", participant_id: `p${id}aaaaaa`, event_id: "E01", issue_date: null,
  subject: "[이음러닝] 테스트 세미나에 참석해 주셔서 감사합니다",
  body: "{{호칭}}, 안녕하십니까.\n\n감사합니다.\n\n이음러닝 마케팅본부장 {{발신자}} 드림",
  status: "ready", reasons: [], article_ids: [], personalization: ["직함 호칭"], policy: policy(), version: 1, edited_by: null,
  scheduled_send_at: "2026-07-10T09:00:00+09:00", sent_at: null, approved_by: null, approved_at: null,
  delay_reason: "승인 지연", overdue: true, overdue_days: 83, ...over,
});
const person = (pid: string): InterestRecord => ({
  participant_id: pid, event_id: "E01", primary_topic: "T",
  tags: [{ topic: "T", source: "pre_question", evidence: "교육 비용은 얼마인가요?", confidence: 1, inferred: false }],
  adoption: { level: "none", evidence: [], reasons: [] },
  recommendation: { article_id: null, title: null, url: null, topic: "T", reason: "관심사 일치", score: 0, answer_status: "글로 안내 가능" },
  engine: "rules", needs_review: false, review_reasons: [], new_topic_suggestion: null, edited_by: null,
});
const MONITOR: ThankYouMonitor = {
  event_id: "E01", name: "테스트 세미나", event_date: "2026-07-09", ended: true, state: "승인 지연",
  scheduled_send_at: "2026-07-10T09:00:00+09:00", approval_alert_at: "2026-07-10T08:30:00+09:00", approval_alert_due: true,
  attendees: 5, drafts: 4, by_status: { ready: 3, blocked: 1 }, sent: 1, unsent: 3, unapproved: 2, overdue: 3,
  delay: { "승인 지연": 3 }, missing: 1, missing_participants: ["p5aaaaaa"], materials_approved: false,
  issues: ["예정 시점(07.10 09:00)이 지났는데 승인되지 않은 초안 3건 → 승인 지연 (FR-063, 정책 §6)"],
  auto_send: { event_id: "E01", enabled: false, updated_by: null, last_run_at: null, last_result: null },
};
const DATA: DraftsData = {
  eventId: "E01", monitor: [MONITOR],
  event: { event_id: "E01", name: "테스트 세미나", event_type: "t", event_date: "2026-07-09", applications: 6, attended: 5, absent: 1, unknown: 0 },
  people: ["p1aaaaaa", "p2aaaaaa", "p3aaaaaa", "p4aaaaaa", "p5aaaaaa", "p6aaaaaa"].map(person),
  attended: ["p1aaaaaa", "p2aaaaaa", "p3aaaaaa", "p4aaaaaa", "p5aaaaaa"],
  names: { p1aaaaaa: "홍길동", p2aaaaaa: "김대표", p3aaaaaa: "이설문", p4aaaaaa: "박보냄", p5aaaaaa: "최누락" },
  thankYou: [
    draft(1),
    draft(2, { reasons: ["한 통씩 확인 필요: 대표·임원"] }),
    draft(3, { status: "blocked", reasons: ["만족도 설문 링크가 비어 있어 승인할 수 없음 (FR-198)"] }),
    draft(4, { sent_at: "2026-10-01T09:00:00+09:00", approved_at: "2026-10-01T08:00:00+09:00", approved_by: "web.head", delay_reason: null, overdue: false }),
  ],
  custom: [],
  regular: [],
};
const PREVIEW = {
  draft_id: 1, kind: "thank_you" as const, status: "ready" as const, reasons: [], version: 1,
  from: "이음러닝 마케팅본부장 김본부 <marketing@ieumlearning.example>", to: "김대표 대표이사님 <ceo@a-corp.example>",
  subject: "제목", body: "김대표 대표이사님, 안녕하십니까.", links: [], articles: [], personalization: [], policy: policy(),
};

describe("메일 초안 화면", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    actions.fetchPreview.mockResolvedValue(ok(PREVIEW));
    actions.fetchInterest.mockResolvedValue(ok(person("p1aaaaaa")));
    actions.approveDraft.mockResolvedValue(ok(draft(2)));
    actions.approveThankYou.mockResolvedValue(ok({ approved: 1, needs_individual: 1 }));
    actions.virtualSend.mockResolvedValue(ok({ sent: 1, not_approved: 1 }));
    actions.setAutoSend.mockResolvedValue(ok({ event_id: "E01", enabled: true, updated_by: "web.head", last_run_at: null, last_result: null }));
    actions.runAutoSend.mockResolvedValue(ok([{ event_id: "E01", sent: 2, not_approved: 1 }]));
    actions.setMaterialsApproval.mockResolvedValue(ok({ event_id: "E01", approved: true, drafts: {} }));
  });
  afterEach(() => cleanup());

  const view = (over: Partial<{ data: DraftsData; canEdit: boolean; isHead: boolean }> = {}) =>
    render(<MailDrafts data={over.data ?? DATA} canEdit={over.canEdit ?? true} isHead={over.isHead ?? false} />);

  it("탭·대상 요약·행 종류(누락/제한/개별/보냄/제외)와 이름 (아이디), 이메일 없음", async () => {
    view();
    expect(screen.getByText("대상 6명 · 발송 4 / 제외 2")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /감사 메일/ })).toHaveTextContent("4");
    const text = within(screen.getByRole("list", { name: "발송 대상 목록" })).getAllByRole("listitem").map((r) => r.textContent ?? "");
    expect(text[0]).toContain("최누락 (p5aaaa)");                                      // 담당자가 먼저 볼 '누락'이 앞에, 이름 (아이디)
    expect(text[0]).toMatch(/누락/);
    expect(text.some((t) => t.includes("개별") && t.includes("대표·임원"))).toBe(true);
    expect(text.some((t) => t.includes("제한") && t.includes("설문 링크가 비어 있어"))).toBe(true);
    expect(text.some((t) => t.includes("보냄(가상)"))).toBe(true);
    expect(text.some((t) => t.includes("참가자 (p6aaaa)") && t.includes("불참"))).toBe(true);   // 이름을 모르면 아이디만
    expect(text.join("")).not.toMatch(/@a-corp/);
    expect(screen.getByRole("region", { name: "감사 메일 운영" })).toHaveTextContent("승인 지연");
    expect(screen.getByRole("list", { name: "담당자 확인 필요" })).toHaveTextContent("FR-063");
  });

  it("받는 사람은 이름 (아이디)와 가린 이메일, 본문은 토큰 상태, 운영 매니저는 승인 요청을 못 누른다", async () => {
    const user = userEvent.setup();
    view();
    await user.click(screen.getByText("대표·임원 · 개별 승인"));
    await waitFor(() => expect((screen.getByLabelText("받는 사람") as HTMLInputElement).value).toMatch(/\*\*\*@a-corp\.example/));
    const to = (screen.getByLabelText("받는 사람") as HTMLInputElement).value;
    expect(to).toContain("김대표 (p2aaaa)");
    expect(to).not.toContain("ceo@");
    expect((screen.getByLabelText("본문") as HTMLTextAreaElement).value).toContain("{{호칭}}");
    expect(screen.getByRole("button", { name: "승인 요청" })).toBeDisabled();
  });

  it("본부장은 한 통씩 승인하고 문안 일괄 승인·가상 발송을 호출한다", async () => {
    const user = userEvent.setup();
    view({ isHead: true });
    await user.click(screen.getByText("대표·임원 · 개별 승인"));
    await user.click(await screen.findByRole("button", { name: "승인" }));
    expect(actions.approveDraft).toHaveBeenCalledWith(2);
    await user.click(screen.getByRole("button", { name: "문안 일괄 승인" }));
    expect(actions.approveThankYou).toHaveBeenCalledWith("E01");
    await user.click(screen.getByRole("button", { name: "가상 발송" }));
    expect(actions.virtualSend).toHaveBeenCalledWith("E01");
    await screen.findByText(/가상 발송 1건/);
  });

  it("보낸 초안은 편집·재생성할 수 없다", async () => {
    const user = userEvent.setup();
    view({ isHead: true });
    await user.click(screen.getByText("가상 발송 완료"));
    expect(screen.getByLabelText("본문")).toHaveAttribute("readonly");
    expect(screen.getByRole("button", { name: "재생성" })).toBeDisabled();
  });

  it("목록에서 여러 건을 체크해 선택 승인·선택 가상 발송을 하고, 보낸·제외 건은 고를 수 없다", async () => {
    const user = userEvent.setup();
    view({ isHead: true });
    expect(screen.getByRole("checkbox", { name: /박보냄.*선택/ })).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: /참가자 \(p6aaaa\).*선택/ })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /홍길동.*선택/ }));
    await user.click(screen.getByRole("checkbox", { name: /김대표.*선택/ }));
    const bulk = screen.getByRole("group", { name: "선택한 초안 일괄 처리" });
    expect(bulk).toHaveTextContent("선택 2건");
    await user.click(within(bulk).getByRole("button", { name: "선택 승인" }));
    expect(actions.approveThankYou).toHaveBeenCalledWith("E01", [1, 2]);
    await waitFor(() => expect(screen.queryByRole("group", { name: "선택한 초안 일괄 처리" })).not.toBeInTheDocument());
    await user.click(screen.getByRole("checkbox", { name: "현재 목록 전체 선택" }));
    await user.click(within(screen.getByRole("group", { name: "선택한 초안 일괄 처리" })).getByRole("button", { name: "선택 가상 발송" }));
    const ids = actions.virtualSend.mock.calls.at(-1)?.[1] as number[];
    expect(ids).toEqual(expect.arrayContaining([1, 2, 3]));
    expect(ids).not.toContain(4);                                                    // 보낸 초안은 빠진다
  });

  it("예약 자동 발송은 본부장만 켠다", async () => {
    const user = userEvent.setup();
    view({ isHead: true });
    const toggle = within(screen.getByRole("region", { name: "감사 메일 운영" })).getByRole("checkbox", { name: /예약 자동 발송/ });
    await user.click(toggle);
    expect(actions.setAutoSend).toHaveBeenCalledWith("E01", true);
    cleanup();
    view({ isHead: false });
    expect(within(screen.getByRole("region", { name: "감사 메일 운영" })).getByRole("checkbox", { name: /예약 자동 발송/ })).toBeDisabled();
  });

  it("선택 일괄·자동 발송을 모르는 이전 서버에서는 체크박스와 자동 발송을 막는다", () => {
    const legacy = { ...MONITOR } as Partial<ThankYouMonitor>;
    delete legacy.auto_send;
    view({ isHead: true, data: { ...DATA, monitor: [legacy as ThankYouMonitor] } });
    expect(screen.queryAllByRole("checkbox", { name: /선택$/ })).toHaveLength(0);
    expect(screen.queryByRole("checkbox", { name: /예약 자동 발송/ })).not.toBeInTheDocument();
    expect(screen.getByText(/서버가 선택 일괄 처리·예약 자동 발송을 아직 지원하지 않습니다/)).toBeInTheDocument();
  });
});
