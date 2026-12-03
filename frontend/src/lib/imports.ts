// 업로드 검증·확정에서 서버와 화면이 함께 쓰는 형식입니다.

export type ImportKind = "roster" | "survey" | "contacts";

export type ImportIssue = {
  row: number;
  kind: "invalid" | "unknown_value" | "duplicate";
  field: string;
  value: string;
  message: string;
};

export type ImportPreview = {
  total: number;
  succeeded: number;
  failed: number;
  duplicates: number;
  needs_review: number;
  template: string | null;
  matched_columns: number;
  link_review_count?: number | null;
  standardized_xlsx?: string | null;
  standardizations: {
    field: string;
    original: string;
    standard: string;
    rule: string;
  }[];
  issues: ImportIssue[];
  /** 저장되지만 연락처를 확인해야 하는 설문 응답 */
  contact_checks: { row: number; event_id: string }[];
};

export type Failure = { ok: false; message: string };
export type ValidateResult = { ok: true; preview: ImportPreview } | Failure;
export type ConfirmResult = { ok: true; summary: string } | Failure;
