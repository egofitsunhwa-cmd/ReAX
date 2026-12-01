// Figma 노드 12:454 "Pagination"
export function Pagination({
  summary,
  page,
  pages,
  pageCount,
  onChange,
}: {
  summary: string;
  page: number;
  /** 번호로 보여줄 페이지 */
  pages: number[];
  pageCount: number;
  onChange: (page: number) => void;
}) {
  return (
    <div className="flex h-12 items-center gap-2 px-4">
      <p className="flex-1 text-xs text-ds-muted">{summary}</p>
      <PageButton
        label="‹"
        name="이전 페이지"
        disabled={page === 1}
        onClick={() => onChange(page - 1)}
      />
      {pages.map((number) => (
        <PageButton
          key={number}
          label={String(number)}
          name={`${number}페이지`}
          active={number === page}
          onClick={() => onChange(number)}
        />
      ))}
      <PageButton
        label="›"
        name="다음 페이지"
        disabled={page === pageCount}
        onClick={() => onChange(page + 1)}
      />
    </div>
  );
}

/** 현재 페이지를 포함해 최대 3개의 번호를 고릅니다. */
export function pageWindow(page: number, pageCount: number, size = 3) {
  const first = Math.max(
    1,
    Math.min(page - Math.floor(size / 2), pageCount - size + 1),
  );
  return Array.from(
    { length: Math.min(size, pageCount) },
    (_, index) => first + index,
  );
}

function PageButton({
  label,
  name,
  active,
  disabled,
  onClick,
}: {
  label: string;
  name: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={name}
      aria-current={active ? "page" : undefined}
      disabled={disabled}
      onClick={onClick}
      className={`flex size-7 items-center justify-center rounded-md border text-xs font-medium ${
        active
          ? "border-ds-brand-500 bg-ds-brand-50 text-ds-brand-600"
          : "border-ds-line bg-ds-surface"
      }`}
    >
      {label}
    </button>
  );
}
