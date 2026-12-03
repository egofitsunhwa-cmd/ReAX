import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

import { useAutoRefresh } from "./use-auto-refresh";

function Probe({ dialog = false }: { dialog?: boolean }) {
  useAutoRefresh(30_000);
  return dialog ? <div role="dialog">입력 중</div> : null;
}

describe("useAutoRefresh — 다른 사람이 바꾼 것이 새로고침 없이 보이게 (화면 점검 12-03)", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    refresh.mockClear();
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it("30초마다 데이터를 다시 받는다", () => {
    render(<Probe />);
    vi.advanceTimersByTime(29_000);
    expect(refresh).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1_000);
    expect(refresh).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(30_000);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("다른 창에 있다가 돌아오면 바로 한 번 받는다 (focus 와 visibilitychange 가 같이 와도 한 번)", () => {
    render(<Probe />);
    vi.advanceTimersByTime(5_000);
    window.dispatchEvent(new Event("focus"));
    document.dispatchEvent(new Event("visibilitychange"));
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("입력 창이 열려 있으면 건너뛴다", () => {
    render(<Probe dialog />);
    vi.advanceTimersByTime(90_000);
    expect(refresh).not.toHaveBeenCalled();
  });
});
