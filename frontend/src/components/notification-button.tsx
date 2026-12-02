// 상단바 알림 버튼 (Figma 12:299 Topbar). 본부장에게는 대기 중인 연락 기준 변경 요청 수를 보여 주고 연락 기준 화면으로 보낸다 (FR-105).
// 다른 역할은 아직 알림 종류가 없어 시안의 고정 모양(숫자 3)을 그대로 둔다. C 파트(한지원)
import Link from "next/link";

const base = "flex items-center gap-1.5 rounded-lg border border-ds-line px-2.5 py-[7px] text-xs font-medium";
const badge = "rounded-full bg-ds-danger-500 px-1.5 py-px text-[11px] text-white";

/**
 * pending: 본부장의 대기 중인 변경 요청 수. 없으면(undefined) 시안의 고정 모양.
 * 요청이 0 이면 숫자 없이 버튼만 보이고, 있으면 `알림 N` 으로 연락 기준 화면에 간다.
 */
export function NotificationButton({ pending }: { pending?: number }) {
  if (pending === undefined) {
    return (
      <button type="button" className={base}>
        알림
        <span className={badge}>3</span>
      </button>
    );
  }
  return (
    <Link
      href="/contact-criteria"
      className={base}
      aria-label={pending > 0 ? `알림 ${pending}건: 연락 기준 변경 요청` : "알림"}
    >
      알림
      {pending > 0 && <span className={badge}>{pending}</span>}
    </Link>
  );
}
