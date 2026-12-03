import { describe, expect, it } from "vitest";

import { draftHref } from "./topbar";

const mail = { draft_id: 7, kind: "custom" as const, kind_label: "맞춤 연락", event_id: "E01", issue_date: null, subject: "s", recipient: "r", status: "ready", approved: false, sent: false };

describe("draftHref", () => {
  it("행사 메일은 행사·탭·초안을, 회차 메일은 회차를 주소에 담는다", () => {
    expect(draftHref(mail)).toBe("/drafts?tab=custom&draft=7&event=E01");
    expect(draftHref({ ...mail, kind: "regular", event_id: null, issue_date: "2026-10-05" })).toBe("/drafts?tab=regular&draft=7&issue=2026-10-05");
  });
});
