"use client";

import { Button } from "@/components/ui/button";

export default function ErrorPage({ retry }: { retry: () => void }) {
  return (
    <div role="alert" className="space-y-3">
      <h2 className="text-lg font-semibold">데이터를 불러오지 못했습니다.</h2>
      <p className="text-muted-foreground">
        백엔드 API 서버와 DB가 실행 중인지 확인한 뒤 다시 시도해 주십시오.
      </p>
      <Button onClick={() => retry()}>다시 시도</Button>
    </div>
  );
}
