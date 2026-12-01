// Figma 공통 컴포넌트(Button, Badge)

const buttonBase =
  "rounded-[10px] text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50";

export const button = {
  primary: `${buttonBase} bg-ds-brand-500 px-4 py-2 text-white`,
  secondary: `${buttonBase} border border-ds-line bg-ds-surface px-4 py-2`,
  text: `${buttonBase} px-4 py-2 text-ds-brand-600`,
};

const tones = {
  neutral: "bg-ds-neutral text-ds-muted",
  brand: "bg-ds-brand-50 text-ds-brand-600",
  warn: "bg-ds-warn-50 text-ds-warn-600",
  danger: "bg-ds-danger-50 text-ds-danger-500",
  info: "bg-ds-info-50 text-ds-info-500",
};

export function Badge({
  tone = "neutral",
  children,
}: {
  tone?: keyof typeof tones;
  children: React.ReactNode;
}) {
  return (
    <span
      className={`rounded-full px-2.5 py-1 text-xs font-medium whitespace-nowrap ${tones[tone]}`}
    >
      {children}
    </span>
  );
}

// 대체 글꼴의 넓은 글리프에도 Figma와 같은 폭을 유지합니다.
export function Caret() {
  return (
    <span aria-hidden className="inline-flex w-1 justify-center">
      ▾
    </span>
  );
}
