import argparse
import json
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
EVENT_IDS = ("E01", "E02", "E03", "E04", "E05", "E06")


def find_workbook(data_dir, pattern):
    matches = sorted(path for path in data_dir.glob(pattern) if path.is_file())
    if len(matches) != 1:
        raise ValueError(
            f"{data_dir}: {pattern}에 해당하는 엑셀 파일이 한 개여야 합니다."
        )
    return matches[0]


def seed(data_dir, database_url):
    sys.path.insert(0, str(BACKEND))
    from app.ingestion.contact_import import import_contacts
    from app.ingestion.event_roster import import_roster, load_event, load_roster
    from app.ingestion.survey_import import import_survey_workbook
    from app.modules.participants.queries import event_summary

    event_file = find_workbook(data_dir, "00_행사목록*.xlsx")
    roster_files = {
        event_id: find_workbook(data_dir, f"01_참가자명단_{event_id}_*.xlsx")
        for event_id in EVENT_IDS
    }
    survey_file = find_workbook(data_dir, "02_만족도설문*.xlsx")
    contact_file = find_workbook(data_dir, "04_후속연락기록*.xlsx")
    for event_id, roster in roster_files.items():
        load_event(event_file, event_id)
        load_roster(roster)

    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    engine = create_engine(database_url)
    try:
        for event_id, roster in roster_files.items():
            import_roster(engine, event_file, roster, event_id, {})
        surveys = import_survey_workbook(engine, survey_file)
        contacts = import_contacts(engine, contact_file)
        events = []
        with engine.connect() as conn:
            for event_id in EVENT_IDS:
                summary = event_summary(conn, event_id)
                events.append(
                    {
                        "event_id": event_id,
                        "applications": summary["applications"],
                        "attended": summary["attended"],
                    }
                )
        return {"events": events, "surveys": surveys, "contacts": contacts}
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(
        description="ReAx 로컬 개발 DB에 데모 데이터를 적재합니다."
    )
    parser.add_argument(
        "--data-dir", type=Path, default=ROOT / "data" / "raw" / "가상데이터"
    )
    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error("로컬 개발 PostgreSQL의 DATABASE_URL을 설정해 주세요.")
    try:
        url = make_url(database_url)
    except ArgumentError:
        parser.error("DATABASE_URL 형식을 확인해 주세요.")
    if url.drivername != "postgresql+psycopg" or not url.database:
        parser.error(
            "DATABASE_URL에 postgresql+psycopg 드라이버와 개발 DB 이름을 지정해 주세요."
        )
    try:
        result = seed(args.data_dir, database_url)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    except SQLAlchemyError as exc:
        parser.error(
            f"DB 초기화 실패 ({type(exc).__name__}). 접속 설정과 DB 상태를 확인해 주세요."
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
