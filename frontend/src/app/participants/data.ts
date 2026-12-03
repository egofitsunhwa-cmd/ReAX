import { get } from "@/lib/api";
import { bFetch } from "@/lib/b/api";
import { getSession } from "@/lib/b/role-server";
import type { InterestRecord } from "@/lib/b/types";
import {
  type Filters,
  type MergeProfile,
  PAGE_SIZE,
  type ParticipantPage,
  type Row,
  type Tag,
} from "@/lib/participants";

const EMPTY = "—";

type Participant = {
  participant_id: string;
  name: string;
  email: string;
  company_name_normalized: string | null;
  company_size: string | null;
  job_title: string | null;
  updated_at: string;
  current_consent: "opted_in" | "opted_out" | "unknown" | null;
  consent_conflict: boolean;
  participations: {
    event_id: string;
    attendance_status: "attended" | "absent" | "unknown";
  }[];
  last_contact: { contact_date: string; method: string } | null;
};

type Survey = {
  response_id: string;
  event_id: string;
  respondent_email?: string | null;
  responded_at?: string;
  raw_answers?: Record<string, string | number | null>;
};

type RosterContact = {
  check_id: string;
  event_id: string;
  name: string;
  company: string | null;
  job_title: string | null;
  attendance_status: "attended" | "absent" | "unknown";
  consent_status: "opted_in" | "opted_out" | "unknown";
};

type Candidate = { participants: { participant_id: string }[] };

const CONSENT: Record<string, Tag> = {
  opted_in: { label: "동의", tone: "brand" },
  opted_out: { label: "미동의", tone: "danger" },
  unknown: { label: "확인 필요", tone: "warn" },
};

/** 병합 권한 토큰: 로그인한 운영 매니저의 세션 토큰. 아니면(다른 역할) 병합 기능은 숨김. 기존 로컬 토큰 설정도 계속 인정. */
export async function mergeToken() {
  const session = await getSession();
  if (session?.role === "ops") return session.token;
  return process.env.REAX_LOCAL_MERGE_MANAGER_TOKEN || null;
}

export function maskEmail(email: string) {
  const at = email.lastIndexOf("@");
  return at < 1 ? "***" : `${email[0]}***${email.slice(at)}`;
}

/**
 * 동일인 후보. 운영 매니저로 로그인했을 때만 볼 수 있는 보조 정보라, 권한이 없거나 서버가 거절해도
 * 대시보드·참가자 화면 전체가 오류로 바뀌지 않도록 null(조회 불가)로 돌려줍니다.
 */
export async function getCandidates() {
  const token = await mergeToken();
  if (!token) return null;
  try {
    return await get<Candidate[]>("/api/participants/merge-candidates", token);
  } catch {
    return null;
  }
}

export function getParticipants() {
  return get<Participant[]>("/api/participants");
}

function attendedCount(person: Participant) {
  return person.participations.filter((p) => p.attendance_status === "attended")
    .length;
}

function historyTags(person: Participant): Tag[] {
  const attended = attendedCount(person);
  if (attended >= 2) {
    return [
      { label: `${attended}회`, tone: "brand" },
      { label: "재참석", tone: "info" },
    ];
  }
  if (attended === 1) return [{ label: "1회", tone: "neutral" }];
  const absent = person.participations.filter(
    (p) => p.attendance_status === "absent",
  ).length;
  return absent ? [{ label: `불참 ${absent}회`, tone: "danger" }] : [];
}

function affiliation(person: Participant) {
  return (
    [person.company_name_normalized, person.job_title]
      .filter(Boolean)
      .join(" · ") || EMPTY
  );
}

function participantRow(person: Participant, candidate: boolean, topic: string | null): Row {
  const contact = person.last_contact;
  return {
    id: person.participant_id,
    name: person.name,
    email: person.email,
    affiliation: affiliation(person),
    companySize: person.company_size,
    history: candidate
      ? [{ label: "동일인 후보", tone: "warn" }]
      : historyTags(person),
    consent: person.current_consent ? CONSENT[person.current_consent] : null,
    lastContact: contact
      ? `${contact.contact_date.slice(5).replace("-", ".")} ${contact.method}`
      : EMPTY,
    topic,
  };
}

function surveyRow(survey: Survey, label: string): Row {
  return {
    id: survey.response_id,
    name: `${survey.event_id} 설문 응답`,
    email: survey.respondent_email
      ? maskEmail(survey.respondent_email)
      : "이메일 없음",
    affiliation: EMPTY,
    companySize: null,
    ...(survey.raw_answers && survey.responded_at ? {
      survey: {
        eventId: survey.event_id,
        respondedAt: survey.responded_at,
        answers: {
          ...survey.raw_answers,
          q8: typeof survey.raw_answers.q8 === "string" && survey.raw_answers.q8.trim()
            ? maskEmail(survey.raw_answers.q8.trim())
            : null,
        },
      },
    } : {}),
    history: [{ label, tone: "warn" }],
    consent: null,
    lastContact: EMPTY,
    topic: null,
  };
}

/** 참가자별 대표 관심 분야(가장 최근 행사 기준). 권한이 없거나 API 가 없으면 비웁니다 — 목록은 그대로 보입니다. */
async function loadTopics(): Promise<Map<string, string>> {
  try {
    const records = await bFetch<InterestRecord[]>("/api/interests");
    const latest = new Map<string, InterestRecord>();
    for (const r of records) {
      if (r.primary_topic === "분류 불가") continue;
      const prev = latest.get(r.participant_id);
      if (!prev || r.event_id > prev.event_id) latest.set(r.participant_id, r);
    }
    return new Map([...latest].map(([id, r]) => [id, r.primary_topic]));
  } catch {
    return new Map();
  }
}

export async function loadParticipantPage(
  filters: Filters,
): Promise<ParticipantPage> {
  const session = await getSession();
  const canEditContact = session?.role === "head" || session?.role === "ops";
  const [people, candidates, contact, unlinked, topics] = await Promise.all([
    getParticipants(),
    getCandidates(),
    canEditContact
      ? bFetch<RosterContact[]>("/api/participants/roster-contact-checks")
      : Promise.resolve(null),
    filters.tab === "unlinked"
      ? bFetch<Survey[]>("/api/surveys/unlinked/answers")
      : get<Survey[]>("/api/surveys/unlinked"),
    loadTopics(),
  ]);
  const candidateIds = new Set(
    candidates?.flatMap((pair) =>
      pair.participants.map((p) => p.participant_id),
    ),
  );
  const conflicts = people.filter((person) => person.consent_conflict);
  const keyword = filters.query.trim().toLowerCase();

  let rows: Row[];
  if (filters.tab === "contact") {
    const attendance: Record<RosterContact["attendance_status"], Tag> = {
      attended: { label: "참석", tone: "brand" },
      absent: { label: "불참", tone: "danger" },
      unknown: { label: "미확정", tone: "neutral" },
    };
    rows = (contact ?? []).filter((row) =>
      (!filters.eventId || row.event_id === filters.eventId) &&
      `${row.event_id} ${row.name} ${row.company ?? ""} ${row.job_title ?? ""}`.toLowerCase().includes(keyword)
    ).map((row) => ({
      id: row.check_id, name: row.name, email: "", affiliation: EMPTY, companySize: null,
      history: [], consent: null, lastContact: EMPTY, topic: null,
      rosterContact: {
        eventId: row.event_id, company: row.company, jobTitle: row.job_title,
        attendance: attendance[row.attendance_status], consent: CONSENT[row.consent_status],
      },
    }));
  } else if (filters.tab === "unlinked") {
    rows = unlinked.filter((survey) =>
      (!filters.eventId || survey.event_id === filters.eventId) &&
      `${survey.event_id} ${survey.respondent_email ?? ""}`.toLowerCase().includes(keyword)
    ).map((survey) => surveyRow(survey, "미식별 설문"));
  } else {
    const source =
      filters.tab === "conflict"
        ? conflicts
        : filters.tab === "duplicate"
          ? people.filter((p) => candidateIds.has(p.participant_id))
          : people;
    rows = source
      .filter((person) => {
        const text = `${person.name} ${person.company_name_normalized ?? ""} ${person.job_title ?? ""} ${person.email}`;
        // 행사를 고르면 참석 여부는 그 행사의 기록에 적용합니다.
        const inEvent = person.participations.filter(
          (p) => !filters.eventId || p.event_id === filters.eventId,
        );
        return (
          text.toLowerCase().includes(keyword) &&
          (!filters.eventId || inEvent.length > 0) &&
          (!filters.attendance ||
            inEvent.some((p) => p.attendance_status === filters.attendance)) &&
          (!filters.consent || person.current_consent === filters.consent) &&
          (!filters.topic || topics.get(person.participant_id) === filters.topic) &&
          matchVisits(attendedCount(person), filters.visits) &&
          (!filters.contacted ||
            (filters.contacted === "yes") === (person.last_contact !== null))
        );
      })
      .map((person) =>
        participantRow(person, candidateIds.has(person.participant_id), topics.get(person.participant_id) ?? null),
      );
  }

  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const page = Math.min(Math.max(1, Math.trunc(filters.page) || 1), pageCount);
  return {
    rows: rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE),
    total: rows.length,
    page,
    topics: [...new Set(topics.values())].sort(),
    counts: {
      all: people.length,
      duplicate: candidates === null ? null : candidateIds.size,
      contact: contact?.length ?? null,
      unlinked: unlinked.length,
      conflict: conflicts.length,
    },
  };
}

function matchVisits(attended: number, visits: Filters["visits"]) {
  if (visits === "0") return attended === 0;
  if (visits === "1") return attended === 1;
  if (visits === "2+") return attended >= 2;
  return true;
}

export function mergeProfile(person: Participant): MergeProfile {
  const consent =
    person.current_consent === "opted_in"
      ? "동의"
      : person.current_consent === "opted_out"
        ? "미동의"
        : "동의 미확인";
  return {
    id: person.participant_id,
    name: person.name,
    email: maskEmail(person.email),
    affiliation: affiliation(person),
    jobTitle: person.job_title ?? "",
    summary: `행사 ${attendedCount(person)}회 · ${consent}`,
  };
}
