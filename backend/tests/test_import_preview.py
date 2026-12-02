"""업로드 검증(저장 안 함)과 통과 행 확정.

데이터를 넣고 지우므로 TEST_DATABASE_URL에 지정한 빈 테스트 DB에서만 실행합니다.
"""

import os
from io import BytesIO

import pytest
from app.db.schema import events, metadata
from app.ingestion.event_roster import (
    ROSTER_HEADERS,
    RosterValidationError,
    load_roster,
    preview_roster,
    save_roster,
)
from app.ingestion.report import ImportReport
from app.ingestion.survey_import import (
    SHEET_HEADERS,
    SurveyValidationError,
    import_survey_workbook,
    preview_survey_workbook,
)
from openpyxl import Workbook
from sqlalchemy import create_engine, func, select

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL 없음")


def workbook(headers, rows, sheet="Sheet"):
    book = Workbook()
    book.active.title = sheet
    for row in (headers, *rows):
        book.active.append(row)
    buffer = BytesIO()
    book.save(buffer)
    buffer.seek(0)
    return buffer


def person(name, email, attendance="O", consent="Y"):
    return (name, "㈜가상", "팀장", email, "", attendance, consent)


@pytest.fixture
def engine():
    engine = create_engine(DATABASE_URL)
    metadata.drop_all(engine)
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            events.insert().values(
                event_id="T01",
                name="테스트 행사",
                event_type="세미나",
                event_date=func.current_date(),
            )
        )
    yield engine
    metadata.drop_all(engine)
    engine.dispose()


def count(engine, table):
    with engine.connect() as conn:
        return conn.scalar(select(func.count()).select_from(metadata.tables[table]))


ROWS = (
    person("가", "a@example.com"),
    person("나", "b@@example.com"),
    person("다", "c@example.com", attendance="참석?"),
    person("라", "a@example.com"),
    person("마", "e@example.com", attendance="X", consent="N"),
)


def roster_file():
    return workbook(ROSTER_HEADERS[0], ROWS)


def preview(engine):
    return preview_roster(engine, "T01", roster_file(), source_name="t.xlsx")


def test_roster_preview_saves_nothing_then_confirms_valid_rows(engine):
    result = preview(engine)

    assert (result["total"], result["succeeded"]) == (5, 2)
    assert (result["failed"], result["needs_review"], result["duplicates"]) == (1, 1, 1)
    assert [issue["row"] for issue in result["issues"]] == [3, 4, 5]
    assert (result["template"], result["matched_columns"]) == ("A", 7)
    assert count(engine, "participants") == 0

    report = ImportReport()
    roster = load_roster(roster_file(), source_name="t.xlsx", report=report)
    with engine.begin() as conn:
        counts = save_roster(conn, "T01", roster, "t.xlsx", report=report)
    assert counts["inserted"] == 2
    assert count(engine, "participants") == 2

    again = preview(engine)
    assert (again["succeeded"], again["duplicates"]) == (0, 3)


def test_roster_without_report_still_rejects_whole_file():
    with pytest.raises(RosterValidationError) as error:
        load_roster(roster_file(), source_name="t.xlsx")
    assert error.value.row == 3


def test_survey_preview_and_confirm(engine):
    def answer(contact):
        return ("T01", "2026-07-09", 5, 5, 9, "도움", "주제", "예", contact, None)

    def survey_file():
        rows = (answer("예"), answer("글쎄"))
        return workbook(SHEET_HEADERS, rows, sheet="응답")

    result = preview_survey_workbook(engine, survey_file(), source_name="s.xlsx")
    assert (result["succeeded"], result["needs_review"]) == (1, 1)
    # 연락 희망 + 이메일 없음은 저장 대상이면서 확인 목록에 표시합니다.
    assert result["contact_checks"] == [{"row": 2, "event_id": "T01"}]
    assert count(engine, "survey_responses") == 0

    with pytest.raises(SurveyValidationError):
        import_survey_workbook(engine, survey_file(), source_name="s.xlsx")

    saved = import_survey_workbook(
        engine, survey_file(), source_name="s.xlsx", report=ImportReport()
    )
    assert (saved["inserted"], saved["contact_check"]) == (1, 1)
    assert count(engine, "survey_responses") == 1

    again = preview_survey_workbook(engine, survey_file(), source_name="s.xlsx")
    assert (again["succeeded"], again["duplicates"]) == (0, 1)
    assert again["contact_checks"] == [{"row": 2, "event_id": "T01"}]
