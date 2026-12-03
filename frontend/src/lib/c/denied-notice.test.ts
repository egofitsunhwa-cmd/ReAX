import { describe, expect, it } from "vitest";

import { deniedNotice } from "./denied-notice";
import { SCREEN_ROLES } from "./role-access";

describe("못 들어가는 화면 안내 (FR-168)", () => {
  it("막힌 화면 이름과 볼 수 있는 역할을 알려 준다", () => {
    expect(deniedNotice("/users")).toBe("'사용자·권한' 화면은 본부장·운영 매니저만 볼 수 있어서 첫 화면으로 이동했습니다.");
    expect(deniedNotice("/approvals/12?tab=x")).toContain(`'${SCREEN_ROLES.find((s) => s.path === "/approvals")!.label}'`);
  });
  it("표에 없는 주소는 일반 안내, 값이 이상하면 안내하지 않는다", () => {
    expect(deniedNotice("/somewhere")).toBe("그 화면은 지금 역할로 볼 수 없어서 첫 화면으로 이동했습니다.");
    expect(deniedNotice(null)).toBeNull();
    expect(deniedNotice("https://evil.example")).toBeNull();
  });
});
