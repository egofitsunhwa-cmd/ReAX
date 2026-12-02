// Figma 노드 20:1387 "O-06 관심사·콘텐츠"
import type { Metadata } from "next";
import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";
import { getRole } from "@/lib/b/role-server";

import { loadInterests } from "./data";
import { InterestContent } from "./interest-content";

export const metadata: Metadata = { title: "관심사·콘텐츠" };

export default function InterestsPage() {
  return (
    <Suspense fallback={<Screen eventCount={null} />}>
      <LoadedScreen />
    </Suspense>
  );
}

async function LoadedScreen() {
  const [result, role] = await Promise.all([loadInterests(), getRole()]);
  if (!result.ok) {
    return (
      <Screen eventCount={null}>
        <p role="alert" className="rounded-[10px] bg-ds-danger-50 px-3.5 py-3 text-sm text-red-700">
          {result.message}
        </p>
      </Screen>
    );
  }
  return (
    <Screen eventCount={result.data.events.length}>
      <InterestContent data={result.data} canEdit={role !== "sales"} isHead={role === "head"} />
    </Screen>
  );
}

function Screen({
  eventCount,
  children,
}: {
  eventCount: number | null;
  children?: React.ReactNode;
}) {
  return (
    <AppShell current="관심사·콘텐츠" breadcrumb="후속 연락 / 관심사·콘텐츠" eventCount={eventCount}>
      {children}
    </AppShell>
  );
}
