"use client";

// C(한지원) FR-168: 못 들어가는 화면 주소로 왔다가 첫 화면으로 보내졌을 때(proxy 가 ?denied= 를 붙임) 맨 위에 안내를 띄운다.
import { useState } from "react";
import { useSearchParams } from "next/navigation";

import { deniedNotice } from "@/lib/c/denied-notice";

export function DeniedNotice() {
  const text = deniedNotice(useSearchParams().get("denied"));
  const [closed, setClosed] = useState(false);
  if (!text || closed) return null;
  return (
    <p role="status" className="flex items-center gap-3 rounded-[10px] bg-ds-warn-50 px-3.5 py-3 text-[13px] text-ds-text">
      <span className="font-medium text-ds-warn-600">권한</span>
      <span className="min-w-0 flex-1">{text}</span>
      <button type="button" onClick={() => setClosed(true)} aria-label="안내 닫기" className="text-ds-muted hover:text-ds-strong">
        ×
      </button>
    </p>
  );
}
