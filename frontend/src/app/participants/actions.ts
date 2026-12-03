"use server";

import { postJson } from "@/lib/api";
import { bFetch, errorText } from "@/lib/b/api";
import type {
  Filters,
  MergePreview,
  MergeResult,
  ParticipantPage,
} from "@/lib/participants";

import {
  getCandidates,
  getParticipants,
  loadParticipantPage,
  mergeProfile,
  mergeToken,
} from "./data";

export async function fetchParticipants(
  filters: Filters,
): Promise<ParticipantPage> {
  return loadParticipantPage(filters);
}

/** 선택한 참가자에 맞는 동일인 후보 쌍을 찾습니다. */
export async function previewMerge(
  selectedIds: string[],
): Promise<MergePreview> {
  const candidates = await getCandidates();
  if (candidates === null) {
    return { ok: false, message: "동일인 후보를 불러올 수 없습니다. 행사 운영 매니저로 로그인해 주십시오." };
  }
  if (selectedIds.length > 2) {
    return { ok: false, message: "병합할 참가자는 두 명까지 선택해 주십시오." };
  }
  const pair = candidates.find((candidate) => {
    const ids = candidate.participants.map((p) => p.participant_id);
    return selectedIds.every((id) => ids.includes(id));
  });
  if (!pair) {
    return {
      ok: false,
      message: selectedIds.length
        ? "이름과 회사가 같은 동일인 후보만 병합할 수 있습니다."
        : "병합할 동일인 후보가 없습니다.",
    };
  }
  const people = await getParticipants();
  const [first, second] = pair.participants
    .map((p) => people.find((x) => x.participant_id === p.participant_id)!)
    // 백엔드와 같은 순서: 최근에 수정한 프로필이 대표가 됩니다.
    .sort(
      (a, b) =>
        Date.parse(b.updated_at) - Date.parse(a.updated_at) ||
        a.participant_id.localeCompare(b.participant_id),
    );
  return { ok: true, profiles: [mergeProfile(first), mergeProfile(second)] };
}

export async function mergeParticipants(
  firstId: string,
  secondId: string,
  keepRepresentativeRecords: boolean,
): Promise<MergeResult> {
  const token = await mergeToken();
  if (!token) {
    return { ok: false, message: "동일인 후보를 불러올 수 없습니다. 행사 운영 매니저로 로그인해 주십시오." };
  }
  const { status, data } = await postJson(
    "/api/participants/merge",
    {
      first_id: firstId,
      second_id: secondId,
      keep_representative_event_records: keepRepresentativeRecords,
    },
    token,
  );
  if (status === 200) return { ok: true };
  if (status === 409) {
    return {
      ok: false,
      conflict: true,
      message: `${data?.detail?.event_id}: 두 프로필에 같은 행사 기록이 있습니다. 계속하면 대표 프로필의 참석·질문·동의 기록만 남습니다.`,
    };
  }
  return {
    ok: false,
    message:
      typeof data?.detail === "string"
        ? data.detail
        : `병합하지 못했습니다. (${status})`,
  };
}

export async function saveContactEmail(id: string, email: string) {
  try {
    await bFetch(`/api/participants/roster-contact-checks/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: { email },
    });
    return { ok: true } as const;
  } catch (error) {
    return { ok: false, message: errorText(error) } as const;
  }
}
