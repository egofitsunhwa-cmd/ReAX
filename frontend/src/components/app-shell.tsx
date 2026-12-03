// Figma 노드 12:233(Sidebar), 12:299(Topbar)
import Image from "next/image";
import Form from "next/form";
import Link from "next/link";
import { Suspense } from "react";

import { logout } from "@/app/login/actions";
import { DeniedNotice } from "@/components/denied-notice";
import { NotificationButton } from "@/components/notification-button";
import { bFetch } from "@/lib/b/api";
import { ROLE_LABEL } from "@/lib/b/role";
import { getRole, getUserName } from "@/lib/b/role-server";
import type { Notifications } from "@/lib/b/topbar";
import { canSeeMenu, canVisit } from "@/lib/c/role-access";

/** href가 없는 메뉴는 화면이 아직 구현되지 않았습니다. */
const NAV: { section: string; items: { label: string; href?: string }[] }[] = [
  {
    section: "운영",
    items: [
      { label: "대시보드", href: "/" },
      { label: "행사 관리", href: "/events" },
      { label: "데이터 등록", href: "/import" },
    ],
  },
  {
    section: "참가자",
    items: [
      { label: "참가자", href: "/participants" },
      { label: "현장 메모", href: "/field-notes" },
    ],
  },
  {
    section: "후속 연락",
    items: [
      { label: "관심사·콘텐츠", href: "/interests" },
      { label: "메일 초안", href: "/drafts" },
      { label: "답변 담당", href: "/answer-assignments" },
      { label: "승인 현황", href: "/approvals" },
      { label: "발송 일정", href: "/sending" },
    ],
  },
  { section: "영업", items: [{ label: "영업 인계", href: "/sales" }] },
  {
    section: "설정",
    items: [{ label: "연락 기준", href: "/contact-criteria" }, { label: "사용자·권한", href: "/users" }],
  },
];

type ShellProps = {
  current: string;
  breadcrumb: string;
  eventCount: number | null;
  children: React.ReactNode;
};

export function AppShell({
  current,
  breadcrumb,
  eventCount,
  children,
}: ShellProps) {
  return (
    <div className="flex min-h-screen min-w-[1200px] bg-ds-canvas leading-[1.21] text-ds-text">
      <Sidebar current={current} eventCount={eventCount} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar breadcrumb={breadcrumb} />
        <main className="flex flex-col gap-5 px-7 py-6">
          {/* C(한지원) FR-168: 막힌 화면 주소로 왔을 때 안내 */}
          <Suspense fallback={null}>
            <DeniedNotice />
          </Suspense>
          {children}
        </main>
      </div>
    </div>
  );
}

function Sidebar({
  current,
  eventCount,
}: {
  current: string;
  eventCount: number | null;
}) {
  return (
    <aside className="sticky top-0 flex h-screen w-[248px] shrink-0 flex-col gap-1.5 overflow-y-auto border-r border-ds-line bg-ds-surface px-3.5 pt-5 pb-4">
      <div className="flex shrink-0 px-1.5 pb-2">
        <div className="flex h-[100px] items-center gap-2">
          <span className="flex size-7 items-center justify-center rounded-lg bg-ds-brand-500 text-[15px] font-bold text-white">
            R
          </span>
          <span className="text-xl font-bold text-ds-strong">ReAX</span>
        </div>
      </div>

      <div className="flex shrink-0 flex-col gap-0.5 rounded-[10px] bg-ds-neutral px-3 py-2.5">
        <p className="text-xs text-ds-muted">
          2026 하반기 · 행사 {eventCount ?? "—"}건
        </p>
        <p className="text-sm font-medium text-ds-strong">행사 후속 관리</p>
      </div>

      {/* C(한지원) FR-168: 역할에 맞는 메뉴만 (권한은 요청할 때 알 수 있어 Suspense 안에서 읽음) */}
      <Suspense fallback={<nav className="flex shrink-0 flex-col gap-0.5" />}>
        <RoleNav current={current} />
      </Suspense>

      <div className="min-h-0 flex-1" />

      <div className="flex shrink-0 items-center gap-2 rounded-lg bg-ds-brand-50 px-3 py-2">
        <Image src="/figma/status-dot.svg" alt="" width={8} height={8} />
        <p className="text-xs font-medium text-ds-brand-600">
          가상 발송 모드 · 실제 발송 차단
        </p>
      </div>

      <div className="flex shrink-0 items-center gap-2.5 px-1.5 pt-2.5">
        <span className="size-8 rounded-full bg-ds-neutral" />
        <Suspense fallback={<div className="h-[31px]" />}>
          <SidebarUser />
        </Suspense>
      </div>
    </aside>
  );
}

function SearchBox({ placeholder = "참가자, 행사, 메일 검색 (Enter)" }: { placeholder?: string }) {
  return (
    <Form action="/search" role="search" className="shrink-0">
      <input
        type="search"
        name="q"
        placeholder={placeholder}
        aria-label="전체 검색"
        maxLength={100}
        className="h-9 w-80 rounded-full bg-ds-neutral px-3.5 text-[13px] placeholder:text-ds-muted"
      />
    </Form>
  );
}

/** 영업팀장은 넘겨받은 참가자만 찾을 수 있어(행사·메일은 안 나옴) 안내를 그에 맞춘다 (플로우 점검 12-03) */
async function RoleSearchBox() {
  const role = await getRole();
  return <SearchBox placeholder={role === "sales" ? "넘겨받은 참가자 검색 (Enter)" : undefined} />;
}

function Topbar({ breadcrumb }: { breadcrumb: string }) {
  return (
    <header className="flex h-16 shrink-0 items-center gap-3 border-b border-ds-line bg-ds-surface px-7">
      <p className="min-w-0 flex-1 text-xs text-ds-muted">{breadcrumb}</p>
      <Suspense fallback={<SearchBox />}>
        <RoleSearchBox />
      </Suspense>
      <Suspense fallback={<NotificationButton />}>
        <TopbarAlerts />
      </Suspense>
      <Suspense fallback={null}>
        <FieldNoteButton />
      </Suspense>
      <Suspense fallback={<span className="h-6 w-[78px]" />}>
        <TopbarRole />
      </Suspense>
    </header>
  );
}

// 권한(쿠키)은 요청할 때만 알 수 있으므로 각각 Suspense 안에서 읽습니다. 정적 셸(로딩 화면)에는 쿠키를 읽는 코드가 없어야 합니다.
async function RoleNav({ current }: { current: string }) {
  const role = await getRole();
  const nav = NAV.map(({ section, items }) => ({ section, items: items.filter((i) => canSeeMenu(role, i.label)) })).filter(
    (s) => s.items.length > 0,
  );
  return (
      <nav className="flex shrink-0 flex-col gap-0.5">
        {nav.map(({ section, items }) => (
          <div key={section} className="flex flex-col gap-0.5">
            <p className="px-3 pt-3 pb-1 text-xs font-medium text-ds-muted">
              {section}
            </p>
            {items.map(({ label, href }) => {
              const active = label === current;
              const className = `flex items-center gap-2.5 rounded-[10px] px-3 py-2.5 text-sm font-medium ${
                active ? "bg-ds-brand-50 text-ds-brand-600" : ""
              }`;
              const content = (
                <>
                  <Image
                    src={
                      active
                        ? "/figma/nav-icon-active.svg"
                        : "/figma/nav-icon.svg"
                    }
                    alt=""
                    width={16}
                    height={16}
                  />
                  {label}
                </>
              );
              return href ? (
                <Link
                  key={label}
                  href={href}
                  className={className}
                  aria-current={active ? "page" : undefined}
                >
                  {content}
                </Link>
              ) : (
                <span key={label} className={className}>
                  {content}
                </span>
              );
            })}
          </div>
        ))}
      </nav>
  );
}

async function SidebarUser() {
  const [role, name] = await Promise.all([getRole(), getUserName()]);
  return (
    <div>
      <p className="text-sm font-medium text-ds-strong">{name}</p>
      <p className="text-xs text-ds-muted">{ROLE_LABEL[role]}</p>
    </div>
  );
}

// C(한지원) FR-168: 현장 메모 화면에 못 들어가는 역할(영업팀장)에게는 버튼을 숨긴다
async function FieldNoteButton() {
  const role = await getRole();
  if (!canVisit(role, "/field-notes")) return null;
  return (
    <Link href="/field-notes" className="rounded-[10px] px-4 py-2 text-sm font-medium text-ds-brand-600">
      + 현장 메모
    </Link>
  );
}

// 역할별로 지금 처리해야 하는 일. 상단바는 모든 화면에 있으므로 실패해도 화면을 막지 않습니다.
async function TopbarAlerts() {
  const data = await bFetch<Notifications>("/api/notifications").catch(() => null);
  return <NotificationButton data={data} />;
}

/** 상단바 우측: 현재 역할과 로그아웃 */
async function TopbarRole() {
  const role = await getRole();
  return (
    <div className="flex items-center gap-2">
      <span className="rounded-full bg-ds-neutral px-2.5 py-1 text-xs font-medium text-ds-muted">{ROLE_LABEL[role]}</span>
      <form action={logout}>
        <button type="submit" className="text-xs font-medium text-ds-muted hover:text-ds-strong">
          로그아웃
        </button>
      </form>
    </div>
  );
}
