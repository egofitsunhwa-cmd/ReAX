// ds.tsx 의 Badge 와 같은 모양에 보라·청록 색을 더한 칩 (관심사별 색 구분, 보냄(가상) 표시용)
const tones = {
  neutral: "bg-ds-neutral text-ds-muted",
  brand: "bg-ds-brand-50 text-ds-brand-600",
  warn: "bg-ds-warn-50 text-ds-warn-600",
  danger: "bg-ds-danger-50 text-ds-danger-500",
  info: "bg-ds-info-50 text-ds-info-500",
  violet: "bg-violet-50 text-violet-600",
  teal: "bg-teal-50 text-teal-700",
};

export type ChipTone = keyof typeof tones;

export function Chip({
  tone = "neutral",
  className = "",
  children,
  title,
}: {
  tone?: ChipTone;
  className?: string;
  children: React.ReactNode;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={`inline-block w-fit rounded-full px-2.5 py-0.5 text-xs leading-5 font-medium whitespace-nowrap ${tones[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export const field =
  "w-full rounded-lg border border-ds-line bg-ds-surface px-3.5 py-2.5 text-sm text-ds-strong read-only:bg-ds-surface";
export const select =
  "h-[35px] rounded-[10px] border border-ds-line bg-ds-surface px-3 text-sm font-medium text-ds-strong";
