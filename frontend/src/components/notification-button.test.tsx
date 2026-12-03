import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { NotificationButton } from "./notification-button";

afterEach(() => cleanup());

describe("상단바 알림", () => {
  it("처리할 일의 종류 수를 숫자로, 항목은 건수와 처리 화면 링크로 보여 준다", () => {
    render(<NotificationButton data={{ role: "ops", count: 2, items: [
      { key: "a", label: "답이 필요한 질문", count: 11, href: "/answer-assignments", urgent: false },
      { key: "b", label: "감사 메일이 지연·누락된 행사", count: 2, href: "/", urgent: true },
    ] }} />);
    expect(screen.getByLabelText("알림 2건")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /답이 필요한 질문\s*11건/ })).toHaveAttribute("href", "/answer-assignments");
  });

  it("할 일이 없으면 숫자 없이 안내한다", () => {
    render(<NotificationButton data={{ role: "head", count: 0, items: [] }} />);
    expect(screen.getByLabelText("알림")).toBeInTheDocument();
    expect(screen.getByText("지금 처리할 일이 없습니다.")).toBeInTheDocument();
  });
});
