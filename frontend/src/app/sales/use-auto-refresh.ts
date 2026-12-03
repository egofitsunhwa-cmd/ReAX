"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** 다른 사람이 바꾼 것(영업팀장의 맡기·결과 입력, 매니저의 영업팀 요청)이 새로고침 없이 보이도록
 *  화면 데이터를 다시 받아 온다 (화면 점검 12-03). 실시간 알림은 아니고 '가볍게':
 *  - 화면이 보이는 동안 every ms 마다 한 번
 *  - 다른 탭·창에 있다가 돌아오는 순간 한 번
 *  - 입력 창(dialog)이 열려 있으면 건너뛴다 (적던 내용이 흔들리지 않게)
 *  router.refresh() 는 서버 데이터만 다시 받고, 고른 체크박스·거르기 같은 화면 상태는 그대로 둔다. */
export function useAutoRefresh(every = 30_000) {
  const router = useRouter();
  useEffect(() => {
    let last = Date.now();
    const tick = () => {
      if (document.visibilityState !== "visible") return;
      if (document.querySelector('[role="dialog"]')) return;
      if (Date.now() - last < 2_000) return; // 돌아올 때 focus·visibilitychange 가 같이 오면 한 번만
      last = Date.now();
      router.refresh();
    };
    const id = window.setInterval(tick, every);
    const onVisible = () => {
      if (document.visibilityState === "visible") tick();
    };
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("focus", tick);
    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("focus", tick);
    };
  }, [router, every]);
}
