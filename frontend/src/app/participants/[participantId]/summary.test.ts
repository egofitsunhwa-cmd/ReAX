import { describe, expect, it } from "vitest";

import type { ContactHistory, InterestProfile } from "@/lib/b/types";

import type { ParticipantDetail } from "./detail";
import { buildSummary } from "./summary";

const person = {
  participant_id: "p1", name: "홍길동", email: "a@b.com", company_name_normalized: "A사", job_title: "대표",
  current_consent: "opted_out", merged_profile_count: 0,
  participations: [
    { participation_id: "1", event_name: "세미나 B", event_date: "2026-08-13", attendance_status: "attended", consent_status: "opted_out" },
    { participation_id: "2", event_name: "세미나 A", event_date: "2026-07-09", attendance_status: "attended", consent_status: "opted_in" },
    { participation_id: "3", event_name: "웨비나 C", event_date: "2026-06-01", attendance_status: "absent", consent_status: null },
  ],
  survey_responses: [], historical_contacts: [],
  field_notes: [{ note_id: "n", recorded_at: "2026-07-09T01:00:00Z", author_id: "ops.lee", message: "견적 요청\n자세한 내용" }],
} as unknown as ParticipantDetail;

const profile = {
  participant_id: "p1",
  interests: [
    { interest_id: "I1", topic: "AI 전환 로드맵", role: "primary", manually_set: false, requires_review: false },
    { interest_id: "I2", topic: "교육 효과 측정", role: "secondary", manually_set: false, requires_review: false },
  ],
  engagement: { registrations: 3, attended: 2 },
  adoption_intent: { status: "considering", source_event_id: "E01" },
  contact_requested: { requested: true },
  needs_answer_events: [], requires_review: true, review_reasons: ["질문 근거가 부족해 확인 필요"],
} as unknown as InterestProfile;

const history = {
  participant_id: "p1", email_registered: true,
  mails: [{ draft_id: 1, kind: "custom", sent_at: "2026-07-14T09:00:00+09:00" }, { draft_id: 2, kind: "regular", sent_at: null }],
  questions: [{ event_id: "E01", question: "도입 비용은?", answer: null, answered_in_field_by: null }],
  past_contacts: [], deliveries: [{ sent: true }, { sent: false }], individual_contacts_sent: 1,
  repeat_blocked: true, repeat_reason: "반복 연락 제한: 최근 연락", reply_tracking: false,
} as unknown as ContactHistory;

describe("buildSummary", () => {
  it("저장된 사실만으로 줄을 만들고 줄마다 출처가 있다", () => {
    const lines = buildSummary(person, profile, history);
    const by = Object.fromEntries(lines.map((l) => [l.key, l]));
    expect(by.events.text).toBe("신청 3회 · 참석 2회 (재참석) · 최근 세미나 B");
    expect(by.interest.text).toBe("AI 전환 로드맵 · 보조 교육 효과 측정");
    expect(by.survey.text).toBe("도입 의향 검토 중 · 연락 희망 예");
    expect(by.consent.text).toBe("미동의");
    expect(by.mails.text).toBe("보냄(가상) 1통 · 준비·예정 1통 · 전달한 글 1편");
    expect(by.notes.text).toBe("1건 · 최근 ops.lee: 견적 요청");
    expect(lines.every((l) => l.source)).toBe(true);
  });

  it("답이 없는 질문·반복 연락 제한·확인 사유는 확인 필요로 표시한다", () => {
    const attention = buildSummary(person, profile, history).filter((l) => l.attention).map((l) => l.key);
    expect(attention).toEqual(expect.arrayContaining(["q-E01", "repeat", "rv-질문 근거가 부족해 확인 필요"]));
  });

  it("질문 줄은 그 행사의 메일 초안 상태를 따르고, 처리할 초안으로 바로 간다", () => {
    const line = (h: ContactHistory) => buildSummary(person, profile, h).find((l) => l.key === "q-E01");
    const withMail = (over: object) => ({ ...history, mails: [{ draft_id: 81, kind: "custom", event_id: "E01", sent_at: null, status: "needs_answer", ...over }] }) as unknown as ContactHistory;
    expect(line(withMail({}))?.action).toEqual({ label: "답변 작성하기", href: "/drafts?tab=custom&draft=81&event=E01" });
    expect(line(withMail({ status: "ready" }))).toMatchObject({ attention: false, action: { label: "메일 초안 보기" } });
    expect(line(withMail({ status: "excluded" }))?.text).toContain("발송 대상에서 제외됨");
    const answered = { ...history, questions: [{ ...history.questions[0], answer: "확인한 기준을 정리해 드립니다." }] } as ContactHistory;
    expect(line(answered)?.action).toBeUndefined();
  });

  it("행사 코드 대신 행사 이름을 쓰고, 답이 필요한 질문 안내를 두 번 적지 않는다", () => {
    const p2 = { ...person, participations: [{ ...person.participations[0], event_id: "E01", event_name: "세미나 B" }] } as ParticipantDetail;
    const prof = { ...profile, review_reasons: ["담당자 답변이 필요한 질문 1건 (E01)", "설문과 질문이 다름 (E01)"] } as InterestProfile;
    const lines = buildSummary(p2, prof, history);
    expect(lines.find((l) => l.key === "q-E01")?.source).toBe("세미나 B 사전 질문");
    const reviews = lines.filter((l) => l.label === "확인 필요").map((l) => l.text);
    expect(reviews).toEqual(["설문과 질문이 다름 (세미나 B)"]);
  });

  it("질문·설문이 없어 누적 프로필이 없으면 직함·행사로 추정한 관심사를 보여 준다", () => {
    const rec = { primary_topic: "현업 부서 자동화", needs_review: false, edited_by: null, tags: [{ inferred: true }] } as unknown as Parameters<typeof buildSummary>[3] extends (infer R)[] | undefined ? R : never;
    const line = buildSummary(person, null, null, [rec]).find((l) => l.key === "interest");
    expect(line?.text).toBe("현업 부서 자동화 (직함·참석 행사로 추정)");
  });

  it("분석·이력이 없으면 명단 기반 줄만 만든다", () => {
    const keys = buildSummary(person, null, null).map((l) => l.key);
    expect(keys).toEqual(["events", "consent", "notes"]);
  });
});
