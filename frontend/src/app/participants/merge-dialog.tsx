"use client";

// Figma 노드 15:1362 "M-04 수동 병합"
import { useState, useTransition } from "react";

import { Badge, button } from "@/components/ds";
import type { MergeProfile } from "@/lib/participants";

import { mergeParticipants } from "./actions";

export function MergeDialog({
  profiles,
  onClose,
  onMerged,
}: {
  profiles: [MergeProfile, MergeProfile];
  onClose: () => void;
  onMerged: () => void;
}) {
  const [first, second] = profiles;
  const [error, setError] = useState<string>();
  // 같은 행사 기록이 겹쳐 대표 기록만 남길지 다시 확인하는 상태
  const [conflict, setConflict] = useState(false);
  const [pending, startTransition] = useTransition();

  function merge() {
    startTransition(async () => {
      try {
        const result = await mergeParticipants(first.id, second.id, conflict);
        if (result.ok) onMerged();
        else {
          setError(result.message);
          setConflict(result.conflict ?? false);
        }
      } catch {
        setError("병합하지 못했습니다.");
      }
    });
  }

  return (
    <dialog
      ref={(node) => {
        if (node && !node.open) node.showModal();
      }}
      onCancel={(e) => {
        e.preventDefault();
        if (!pending) onClose();
      }}
      aria-labelledby="merge-title"
      className="m-auto w-[720px] rounded-2xl border border-ds-line bg-ds-surface p-6 leading-[1.21] text-ds-text shadow-[0px_12px_32px_0px_rgba(15,23,41,0.18)] backdrop:bg-black/30"
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <h2 id="merge-title" className="text-lg font-bold text-ds-strong">
            동일인 수동 병합
          </h2>
          <p className="text-xs text-ds-muted">
            이메일이 같거나 이름·회사가 유사한 후보입니다. 같은 행사 기록이
            겹치면 대표 프로필의 참석·질문·동의 기록만 남습니다.
          </p>
        </div>

        <div className="flex items-start gap-3">
          {profiles.map((profile) => (
            <div
              key={profile.id}
              className="flex min-w-0 flex-1 flex-col gap-1.5 rounded-[10px] bg-ds-neutral p-4 text-xs"
            >
              <p className="text-sm font-medium text-ds-strong">
                {profile.name} ({profile.id.slice(0, 8)})
              </p>
              <p className="truncate">{profile.email}</p>
              <p className="truncate">{profile.affiliation}</p>
              <p>{profile.summary}</p>
            </div>
          ))}
        </div>

        {/* 후보는 이름·회사가 같고 이메일이 다른 프로필입니다. */}
        <div className="flex items-center gap-1.5">
          <Badge tone="brand">이름·회사 일치</Badge>
          <Badge tone="warn">이메일 상이</Badge>
          {first.jobTitle !== second.jobTitle && (
            <Badge tone="warn">직함 상이</Badge>
          )}
        </div>

        {error && (
          <p role="alert" className="text-xs text-ds-danger-500">
            {error}
          </p>
        )}

        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            className={button.secondary}
            disabled={pending}
            onClick={onClose}
          >
            취소
          </button>
          <button
            type="button"
            className={button.primary}
            disabled={pending}
            onClick={merge}
          >
            {conflict ? "대표 기록 유지하고 병합" : "병합"}
          </button>
        </div>
      </div>
    </dialog>
  );
}
