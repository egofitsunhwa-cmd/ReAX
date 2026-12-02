"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

import { Caret } from "@/components/ds";

/**
 * 행사를 바꾸면 주소의 ?event=를 바꿔 그 행사의 참석자 목록을 다시 불러옵니다.
 * 모양은 그대로 두고 투명한 select를 겹쳐 선택하게 합니다.
 */
export function EventPicker({
  events,
  value,
  basePath,
  variant,
}: {
  events: { id: string; label: string }[];
  value: string;
  basePath: string;
  /** mobile: 제목 아래 부제 줄, web: 입력칸 */
  variant: "mobile" | "web";
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const current = events.find((e) => e.id === value)?.label ?? "";

  const select = (
    <select
      value={value}
      disabled={pending}
      aria-label="행사"
      onChange={(e) =>
        startTransition(() =>
          router.replace(`${basePath}?event=${encodeURIComponent(e.target.value)}`),
        )
      }
      className="absolute inset-0 cursor-pointer opacity-0 disabled:cursor-wait"
    >
      {events.map((e) => (
        <option key={e.id} value={e.id}>
          {e.label}
        </option>
      ))}
    </select>
  );

  if (variant === "mobile") {
    return (
      <p className="relative text-xs text-ds-muted">
        {current} <Caret />
        {select}
      </p>
    );
  }
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium">행사</span>
      <span className="relative flex h-10 items-center rounded-lg border border-ds-line bg-ds-surface px-3 text-sm focus-within:border-ds-brand-500">
        <span className="min-w-0 flex-1 truncate">
          {current} <Caret />
        </span>
        {select}
      </span>
    </label>
  );
}
