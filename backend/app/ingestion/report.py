"""저장하지 않는 업로드 검증에서 모으는 결과."""

from base64 import b64encode
from dataclasses import dataclass, field
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell


def standardized_workbook(headers, rows, *, sheet_name):
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(sheet_name)
    sheet.append(headers)
    exported = 0
    for row in rows:
        cells = []
        for value in row:
            cell = WriteOnlyCell(sheet, value=value)
            if isinstance(value, str):
                cell.data_type = "s"
            cells.append(cell)
        sheet.append(cells)
        exported += 1
    with BytesIO() as buffer:
        workbook.save(buffer)
        return b64encode(buffer.getvalue()).decode("ascii") if exported else None


@dataclass
class ImportReport:
    issues: list = field(default_factory=list)
    # (원본 항목, 표준 값, 규칙) -> 원본 값 목록(처음 나온 순서)
    mappings: dict = field(default_factory=dict)
    template: str | None = None
    columns: tuple = ()
    # 저장되지만 연락처를 확인해야 하는 설문 응답
    contact_checks: list = field(default_factory=list)
    standardized_rows: list | None = None

    def add_issue(self, row, kind, column, value, message):
        self.issues.append(
            {
                "row": row,
                "kind": kind,
                "field": column,
                "value": value,
                "message": message,
            }
        )

    def add_mapping(self, column, original, standard, rule):
        originals = self.mappings.setdefault((column, standard, rule), {})
        originals[original or "(빈 값)"] = None

    def summary(self, *, succeeded, unchanged=0):
        kinds = [issue["kind"] for issue in self.issues]
        failed = kinds.count("invalid")
        needs_review = kinds.count("unknown_value")
        duplicates = kinds.count("duplicate") + unchanged
        return {
            "total": succeeded + failed + needs_review + duplicates,
            "succeeded": succeeded,
            "failed": failed,
            "duplicates": duplicates,
            "needs_review": needs_review,
            "template": self.template,
            "matched_columns": len(self.columns),
            "standardizations": [
                {
                    "field": column,
                    "original": " / ".join(originals),
                    "standard": standard,
                    "rule": rule,
                }
                for (column, standard, rule), originals in self.mappings.items()
            ],
            "issues": sorted(self.issues, key=lambda issue: issue["row"]),
            "contact_checks": self.contact_checks,
        }
