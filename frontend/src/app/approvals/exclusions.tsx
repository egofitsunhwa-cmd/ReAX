"use client";

// FR-106 발송 제외 사유: 행사 묶음에서 '제외 N명 → 사람별 사유'. 판단 규칙과 API 는 수신 동의 브랜치에 있다.
import { useState } from "react";

import { Chip } from "@/components/chip";
import { button } from "@/components/ds";

import { fetchExclusions } from "./actions";
import type { Exclusions, MailKind } from "./types";

const REROUTE_LABEL: Partial<Record<MailKind, string>> = { answer: "답변 메일로 감", custom: "맞춤 연락으로 감" };

export function ExclusionsToggle({ eventId, issueDate, kind }: { eventId?: string; issueDate?: string; kind: MailKind }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<Exclusions | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "missing" | "error">("idle");
  const [error, setError] = useState("");

  async function toggle() {
    const next = !open;
    setOpen(next);
    if (!next || data || state === "loading") return;
    setState("loading");
    const r = await fetchExclusions({ eventId, issueDate }, kind);
    if (r.ok) { setData(r.data); setState("idle"); }
    else if (r.missing) setState("missing");
    else { setError(r.message); setState("error"); }
  }

  return (
    <div className="border-t border-ds-line">
      <div className="flex flex-wrap items-center gap-2 px-4 py-2">
        <button type="button" className={button.text} aria-expanded={open} onClick={toggle}>
          {open ? "제외 사유 접기" : "제외 사유 보기"}{data ? ` · 제외 ${data.total}명` : ""}
        </button>
        {data && Object.entries(data.by_reason).map(([reason, n]) => <Chip key={reason}>{reason} {n}</Chip>)}
      </div>
      {open && (
        <div className="px-4 pb-3 text-sm">
          {state === "loading" && <p className="text-ds-muted">불러오는 중…</p>}
          {state === "missing" && (
            <p className="text-ds-muted">제외 사유 목록은 수신 동의 기능(feature/consent-policy)이 합쳐지면 보입니다.</p>
          )}
          {state === "error" && <p role="alert" className="text-ds-danger-500">{error}</p>}
          {data && (data.people.length === 0 ? (
            <p className="text-ds-muted">이 메일에서 빠진 사람이 없습니다.</p>
          ) : (
            <table className="w-full">
              <thead>
                <tr className="border-b border-ds-line text-left text-xs text-ds-muted">
                  <th className="py-2 pr-3 font-medium">받지 않는 분</th>
                  <th className="py-2 pr-3 font-medium">사유</th>
                  <th className="py-2 font-medium">설명</th>
                </tr>
              </thead>
              <tbody>
                {data.people.map((p) => (
                  <tr key={`${p.participant_id}-${p.reason}`} className="border-b border-ds-line last:border-0">
                    <td className="py-2 pr-3">
                      {[p.name, p.job_title].filter(Boolean).join(" ") || "참가자"}
                      {p.company && <span className="text-xs text-ds-muted"> · {p.company}</span>}
                    </td>
                    <td className="py-2 pr-3"><Chip tone="warn">{p.reason}</Chip></td>
                    <td className="py-2 text-xs text-ds-muted">
                      {[p.note, p.rerouted_to ? REROUTE_LABEL[p.rerouted_to] ?? `${p.rerouted_to}(으)로 감` : null].filter(Boolean).join(" · ") || "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        </div>
      )}
    </div>
  );
}
