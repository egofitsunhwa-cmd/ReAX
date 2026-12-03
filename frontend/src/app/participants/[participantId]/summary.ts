// 참가자 요약(FR-183): 이미 저장된 사실만 모아 줄로 만듭니다. 새로운 내용을 지어내지 않고, 줄마다 출처를 붙입니다.
import type { ContactHistory, InterestProfile, InterestRecord } from "@/lib/b/types";

import { withEventNames, type ParticipantDetail } from "./detail";

export type SummaryLine = {
  key: string;
  label: string;
  text: string;
  /** 어디에서 온 정보인지 */
  source: string;
  /** 담당자가 봐야 하는 줄 */
  attention?: boolean;
  /** 이 줄의 일을 처리하는 화면 (답변이 필요한 질문 → 질문 답변 초안) */
  action?: { label: string; href: string };
};

export const ANSWER_REASON = /답변이 필요한 질문/;

type Question = ContactHistory["questions"][number];

function questionState(person: ParticipantDetail, history: ContactHistory, q: Question): Pick<SummaryLine, "text" | "attention" | "action"> {
  const mails = history.mails.filter((m) => m.event_id === q.event_id && (m.kind === "custom" || m.kind === "answer"));
  const mail = mails.find((m) => m.status !== "excluded") ?? mails[0];
  const tab = mail?.kind ?? (person.current_consent === "opted_in" ? "custom" : "answer");
  const href = `/drafts?tab=${tab}${mail ? `&draft=${mail.draft_id}` : ""}&event=${q.event_id}`;
  const quote = `“${q.question}” → `;
  if (q.answer)
    return { text: `${quote}답변 승인됨${q.answered_in_field_by ? ` · 현장에서 ${q.answered_in_field_by}이(가) 답함` : ""}`, attention: false };
  if (mail?.sent_at) return { text: `${quote}답변 메일 발송됨(가상)`, attention: false };
  if (mail?.status === "ready") return { text: `${quote}메일 초안에 답변이 준비됨`, attention: false, action: { label: "메일 초안 보기", href } };
  if (mail?.status === "excluded")
    return { text: `${quote}답변 필요 · 이 행사의 개별 메일은 발송 대상에서 제외됨`, attention: true, action: { label: "메일 초안 보기", href } };
  return { text: `${quote}담당자 답변 필요`, attention: true, action: { label: mail ? "답변 작성하기" : "메일 초안으로", href } };
}

const ADOPTION: Record<string, string> = { yes: "예", considering: "검토 중", no: "아니오" };

export function buildSummary(
  person: ParticipantDetail,
  profile: InterestProfile | null,
  history: ContactHistory | null,
  /** 행사별 분석 결과 (최근 행사 순). 누적 프로필이 없을 때 직함·행사 추정 관심사를 보여 준다 */
  records: InterestRecord[] = [],
): SummaryLine[] {
  const lines: SummaryLine[] = [];
  const eventName = (id: string) => person.participations.find((p) => p.event_id === id)?.event_name ?? id;
  const attended = person.participations.filter((p) => p.attendance_status === "attended");
  lines.push({
    key: "events",
    label: "참여",
    text: `신청 ${person.participations.length}회 · 참석 ${attended.length}회${attended.length >= 2 ? " (재참석)" : ""}${
      attended.length ? ` · 최근 ${attended[0].event_name}` : ""
    }`,
    source: "명단",
  });

  if (profile?.interests.length) {
    const main = profile.interests.find((i) => i.role === "primary") ?? profile.interests[0];
    const others = profile.interests.filter((i) => i !== main).map((i) => i.topic);
    lines.push({
      key: "interest",
      label: "관심 분야",
      text: `${main.topic}${main.manually_set ? " (담당자 지정)" : ""}${others.length ? ` · 보조 ${others.join(", ")}` : ""}`,
      source: "관심사 분석",
      attention: main.requires_review,
    });
  }

  if (!profile?.interests.length && records.length) {
    const r = records[0];
    lines.push({
      key: "interest",
      label: "관심 분야",
      text: `${r.primary_topic}${r.edited_by ? " (담당자 지정)" : r.tags.every((t) => t.inferred) ? " (직함·참석 행사로 추정)" : ""}`,
      source: "관심사 분석",
      attention: r.needs_review,
    });
  }

  // 질문마다 한 줄: 답변 상태는 그 행사의 개별 메일 초안(맞춤 연락·답변 메일)을 기준으로 하고, 처리할 초안으로 바로 갑니다.
  for (const q of history?.questions ?? []) {
    lines.push({ key: `q-${q.event_id}`, label: "질문", source: `${eventName(q.event_id)} 사전 질문`, ...questionState(person, history!, q) });
  }

  if (profile) {
    const intent = profile.adoption_intent.status;
    lines.push({
      key: "survey",
      label: "설문",
      text: `도입 의향 ${intent ? (ADOPTION[intent] ?? intent) : "응답 없음"} · 연락 희망 ${
        profile.contact_requested.requested === null ? "응답 없음" : profile.contact_requested.requested ? "예" : "아니오"
      }`,
      source: "만족도 설문",
      attention: profile.contact_requested.requested === true && !person.email,
    });
  }

  const consent =
    person.current_consent === "opted_in" ? "동의" : person.current_consent === "opted_out" ? "미동의" : "확인 필요";
  lines.push({ key: "consent", label: "수신 동의", text: consent, source: "명단 최신 기록", attention: person.current_consent === null || person.current_consent === "unknown" });

  if (history) {
    const sent = history.mails.filter((m) => m.sent_at).length;
    const pending = history.mails.length - sent;
    const delivered = history.deliveries?.filter((d) => d.sent).length ?? 0;
    lines.push({
      key: "mails",
      label: "메일",
      text: `보냄(가상) ${sent}통 · 준비·예정 ${pending}통${delivered ? ` · 전달한 글 ${delivered}편` : ""}`,
      source: "메일 초안·발송 이력",
    });
    if (history.repeat_blocked)
      lines.push({ key: "repeat", label: "반복 연락 제한", text: history.repeat_reason ?? "최근 개별 연락이 있어 새 개별 연락을 보류", source: "연락 이력", attention: true });
  }

  const notes = person.field_notes;
  lines.push({
    key: "notes",
    label: "현장 메모",
    text: notes.length ? `${notes.length}건 · 최근 ${notes[0].author_id}: ${notes[0].message.split("\n")[0].slice(0, 40)}` : "없음",
    source: "현장 메모",
  });

  // 답이 필요한 질문은 위의 질문 줄에서 보여 주므로 같은 내용을 다시 적지 않습니다.
  for (const reason of profile?.review_reasons ?? [])
    if (!ANSWER_REASON.test(reason))
      lines.push({ key: `rv-${reason}`, label: "확인 필요", text: withEventNames(reason, person), source: "관심사 분석", attention: true });
  return lines;
}
