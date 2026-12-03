// 서버 전용: 상세 API 응답을 화면에 보일 값으로 바꿉니다.
import { getOrNull } from "@/lib/api";
import type { ContactHistory, DraftKind, DraftStatus } from "@/lib/b/types";
import type { Tag } from "@/lib/participants";

type Attendance = "attended" | "absent" | "unknown";
type Consent = "opted_in" | "opted_out" | "unknown";

export type ParticipantDetail = {
  participant_id: string;
  name: string;
  email: string;
  company_name_normalized: string | null;
  job_title: string | null;
  current_consent: Consent | null;
  merged_profile_count: number;
  participations: {
    participation_id: string;
    event_id: string;
    event_name: string;
    event_date: string;
    attendance_status: Attendance;
    consent_status: Consent | null;
  }[];
  survey_responses: {
    response_id: string;
    event_id: string;
    responded_at: string;
    desired_topic: string | null;
  }[];
  historical_contacts: {
    contact_id: string;
    contact_date: string;
    method: string;
    message: string;
    outcome: string;
  }[];
  field_notes: {
    note_id: string;
    recorded_at: string;
    author_id: string;
    message: string;
  }[];
};

export type TimelineItem = {
  id: string;
  /** 정렬용 `YYYY-MM-DD[ HH:mm]` (Asia/Seoul) */
  at: string;
  title: string;
  detail: string;
  /** 마우스를 올렸을 때 보여줄 본문 */
  note?: string;
  tag: Tag;
};

export const ATTENDANCE: Record<Attendance, Tag> = {
  attended: { label: "참석", tone: "brand" },
  absent: { label: "불참", tone: "danger" },
  unknown: { label: "미확정", tone: "neutral" },
};

export const CONSENT: Record<Consent, Tag> = {
  opted_in: { label: "동의", tone: "brand" },
  opted_out: { label: "미동의", tone: "danger" },
  unknown: { label: "확인 필요", tone: "warn" },
};

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export async function getParticipant(id: string) {
  if (!UUID.test(id)) return null;
  return getOrNull<ParticipantDetail>(`/api/participants/${id}`);
}

const seoul = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Seoul",
  dateStyle: "short",
  timeStyle: "short",
});

/** `2026-07-09` → `07.09` */
export function shortDate(value: string) {
  return value.slice(5, 10).replace("-", ".");
}

/** 행사별 동의 기록을 오래된 순서로 이어 보여줍니다. */
export function consentHistory(person: ParticipantDetail) {
  const records = person.participations
    .filter((p) => p.consent_status)
    .reverse()
    .map(
      (p) =>
        `${shortDate(p.event_date)} ${CONSENT[p.consent_status!].label}(명단)`,
    );
  return records.length
    ? `${records.join(" → ")} · 최신 기록 적용`
    : "동의 기록이 없습니다.";
}

const MAIL_KINDS: Record<DraftKind, string> = {
  thank_you: "감사 메일",
  custom: "맞춤 연락",
  answer: "답변 메일",
  regular: "정기 콘텐츠",
  newsletter: "뉴스레터",
};

const MAIL_STATUSES: Record<DraftStatus, Tag> = {
  ready: { label: "초안 준비", tone: "info" },
  needs_answer: { label: "답변 필요", tone: "warn" },
  blocked: { label: "발송 보류", tone: "warn" },
  excluded: { label: "발송 제외", tone: "neutral" },
};

export function timeline(person: ParticipantDetail, mails: ContactHistory["mails"] = []): TimelineItem[] {
  const items: TimelineItem[] = [
    ...mails.map((mail): TimelineItem => {
      const timestamp = mail.sent_at ?? mail.scheduled_send_at;
      const at = timestamp ? seoul.format(new Date(timestamp)) : mail.issue_date ?? "";
      const dateLabel = at ? `${shortDate(at)}${at.length > 10 ? ` ${at.slice(11)}` : ""}` : "";
      const detail = [MAIL_KINDS[mail.kind], dateLabel, mail.event_id].filter(Boolean).join(" · ");
      return {
        id: `mail-${mail.draft_id}`,
        at,
        title: mail.subject || MAIL_KINDS[mail.kind],
        detail,
        tag: mail.sent_at ? { label: "발송 완료", tone: "brand" } : MAIL_STATUSES[mail.status],
      };
    }),
    ...person.historical_contacts.map((contact): TimelineItem => {
      const isReply = contact.method === "이메일 회신";
      return {
        id: contact.contact_id,
        at: contact.contact_date,
        title: isReply ? "이메일 회신" : `과거 연락 · ${contact.method}`,
        detail: `${shortDate(contact.contact_date)} · ${contact.outcome}`,
        note: contact.message,
        tag: isReply ? { label: "회신", tone: "info" } : { label: "연락", tone: "neutral" },
      };
    }),
    ...person.field_notes.map((note) => {
      const at = seoul.format(new Date(note.recorded_at));
      return {
        id: note.note_id,
        at,
        title: "현장 메모 작성",
        detail: `${shortDate(at)} ${at.slice(11)} · ${note.author_id}`,
        note: note.message,
        tag: { label: "메모", tone: "neutral" } as Tag,
      };
    }),
    ...person.survey_responses.map((response) => {
      const at = seoul.format(new Date(response.responded_at));
      const topic = response.desired_topic
        ? `Q5 “${response.desired_topic}”`
        : response.event_id;
      return {
        id: response.response_id,
        at,
        title: "설문 응답 연계",
        detail: `${shortDate(at)} · ${topic}`,
        note: response.desired_topic ?? undefined,
        tag: { label: "설문", tone: "info" } as Tag,
      };
    }),
    ...person.participations.map((p) => ({
      id: p.participation_id,
      at: p.event_date,
      title: `${p.event_name} ${ATTENDANCE[p.attendance_status].label}`,
      detail: `${shortDate(p.event_date)} · 명단 업로드`,
      tag: {
        label: ATTENDANCE[p.attendance_status].label,
        tone: "neutral",
      } as Tag,
    })),
  ];
  return items.sort((a, b) => b.at.localeCompare(a.at));
}

/** 안내 문구에 섞인 행사 코드(E01)를 행사 이름으로 바꿉니다. */
export function withEventNames(text: string, person: ParticipantDetail): string {
  return text.replace(/\bE\d{2}\b/g, (code) => person.participations.find((p) => p.event_id === code)?.event_name ?? code);
}

export const eventNames = (person: ParticipantDetail): Record<string, string> =>
  Object.fromEntries(person.participations.map((p) => [p.event_id, p.event_name]));
