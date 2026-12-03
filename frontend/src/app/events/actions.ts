"use server";

import { revalidatePath } from "next/cache";

import { ApiError, errorText } from "@/lib/b/api";
import { getToken } from "@/lib/b/role-server";

export async function registerEvent(form: FormData) {
  const token = await getToken();
  if (!token) return { message: "다시 로그인해 주세요." };

  const api = process.env.REAX_API_URL ?? "http://127.0.0.1:8000";
  try {
    const response = await fetch(`${api}/api/events`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    });
    if (!response.ok) {
      const { detail } = await response.json();
      throw new ApiError(response.status, typeof detail === "string" ? detail : "행사명, 개최일, 유형, 진행 방식, 참가자 인원 및 자료 링크를 확인해 주세요.");
    }
    const { event_id } = await response.json() as { event_id: string };
    revalidatePath("/events");
    return { eventId: event_id };
  } catch (error) {
    return { message: error instanceof ApiError ? errorText(error) : "행사를 등록하지 못했습니다." };
  }
}
