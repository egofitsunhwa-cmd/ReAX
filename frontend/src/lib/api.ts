// 서버 컴포넌트에서만 호출합니다. 브라우저는 백엔드에 직접 접속하지 않습니다.
import { connection } from "next/server";

const API_URL = process.env.REAX_API_URL ?? "http://127.0.0.1:8000";

export type EventDetail = {
  event_id: string;
  name: string;
  event_type: string;
  event_date: string;
  ended_at: string | null;
  materials_url: string | null;
  survey_url: string | null;
  reported_application_count: number | null;
  reported_attendance_count: number | null;
  applications: number;
  attended: number;
  absent: number;
  unknown: number;
};

async function get<T>(path: string): Promise<T> {
  await connection(); // 빌드 시점이 아니라 요청할 때마다 조회합니다.
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`API ${path} responded ${response.status}`);
  }
  return (await response.json()) as T;
}

export function getEvents() {
  return get<EventDetail[]>("/api/events");
}
