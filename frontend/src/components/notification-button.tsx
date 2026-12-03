// 상단바 알림: "지금 내가 처리해야 하는 일"을 역할별로 보여 주고, 누르면 처리 화면으로 보냅니다.
// 숫자는 처리할 일의 종류 수입니다. 읽음 표시는 없고, 일을 처리하면 사라집니다.
import Link from "next/link";

import type { Notifications } from "@/lib/b/topbar";

const base = "flex cursor-pointer list-none items-center gap-1.5 rounded-lg border border-ds-line px-2.5 py-[7px] text-xs font-medium";
const badge = "rounded-full bg-ds-danger-500 px-1.5 py-px text-[11px] text-white";

/** data 가 없으면(불러오는 중·실패) 숫자 없이 버튼만 보입니다. */
export function NotificationButton({ data }: { data?: Notifications | null }) {
  const count = data?.count ?? 0;
  return (
    <details className="relative">
      <summary className={base} aria-label={count ? `알림 ${count}건` : "알림"}>
        알림
        {count > 0 && <span className={badge}>{count}</span>}
      </summary>
      <div role="menu" aria-label="알림 목록" className="absolute right-0 z-40 mt-2 w-[300px] rounded-xl border border-ds-line bg-ds-surface p-2 shadow-lg">
        {!data ? (
          <p className="px-3 py-2 text-xs text-ds-muted">알림을 불러오지 못했습니다.</p>
        ) : data.items.length === 0 ? (
          <p className="px-3 py-2 text-xs text-ds-muted">지금 처리할 일이 없습니다.</p>
        ) : (
          data.items.map((i) => (
            <Link key={i.key} role="menuitem" href={i.href} className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-ds-text hover:bg-ds-neutral">
              <span className="min-w-0 flex-1">{i.label}</span>
              <span className={`text-xs font-medium ${i.urgent ? "text-ds-danger-500" : "text-ds-strong"}`}>{i.count}건</span>
            </Link>
          ))
        )}
      </div>
    </details>
  );
}
