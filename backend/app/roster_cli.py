import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from uuid import UUID

from app.ingestion.contact_import import import_contacts
from app.ingestion.event_roster import import_roster
from app.ingestion.survey_import import import_survey_workbook, sync_simulated_sheet
from app.modules.interactions.records import add_field_note, contact_review_queue
from app.modules.participants.merges import merge_candidates, merge_participants
from app.modules.participants.queries import (
    event_attendees,
    event_summary,
    participant_detail,
)
from app.modules.surveys.queries import contact_check_queue
from sqlalchemy import create_engine


def main():
    parser = argparse.ArgumentParser(description="ReAx 행사 명단 등록 및 조회")
    commands = parser.add_subparsers(dest="command", required=True)
    register = commands.add_parser("import-roster")
    register.add_argument("event_id")
    register.add_argument("--events", type=Path, required=True)
    register.add_argument("--roster", type=Path, required=True)
    register.add_argument("--ended-at", type=datetime.fromisoformat)
    register.add_argument("--materials-url")
    register.add_argument("--survey-url")
    for command in ("event", "attendees"):
        commands.add_parser(command).add_argument("event_id")
    detail = commands.add_parser("participant")
    identifier = detail.add_mutually_exclusive_group(required=True)
    identifier.add_argument("--email")
    identifier.add_argument("--id", type=UUID)

    commands.add_parser("merge-candidates")
    merge = commands.add_parser("merge-participants")
    merge.add_argument("first_id", type=UUID)
    merge.add_argument("second_id", type=UUID)
    merge.add_argument("--confirm", action="store_true", required=True)
    merge.add_argument("--keep-representative-event-records", action="store_true")

    survey_file = commands.add_parser("import-surveys")
    survey_file.add_argument("file", type=Path)
    simulated_sheet = commands.add_parser("sync-survey-sheet")
    simulated_sheet.add_argument("file", type=Path)
    contact_check = commands.add_parser("survey-contact-check")
    contact_check.add_argument("--event-id")

    contacts = commands.add_parser("import-contacts")
    contacts.add_argument("file", type=Path)
    contact_review = commands.add_parser("contact-review")
    contact_review.add_argument("--event-id")
    note = commands.add_parser("add-field-note")
    note.add_argument("event_id")
    note.add_argument("participant_id", type=UUID)
    note.add_argument("--author-id", required=True)
    note.add_argument("--message", required=True)
    note.add_argument("--commitment")

    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error("DATABASE_URL을 설정해 주세요.")
    engine = create_engine(database_url)
    if args.command == "import-roster":
        if args.ended_at is not None and args.ended_at.utcoffset() is None:
            parser.error("--ended-at에 시간대 오프셋을 포함해 주세요.")
        details = {
            key: getattr(args, key)
            for key in ("ended_at", "materials_url", "survey_url")
            if getattr(args, key) is not None
        }
        try:
            import_roster(engine, args.events, args.roster, args.event_id, details)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if args.command in ("import-surveys", "sync-survey-sheet"):
        try:
            if args.command == "import-surveys":
                result = import_survey_workbook(engine, args.file)
            else:
                result = sync_simulated_sheet(engine, args.file)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    elif args.command in ("import-contacts", "add-field-note"):
        try:
            if args.command == "import-contacts":
                result = import_contacts(engine, args.file)
            else:
                result = add_field_note(
                    engine,
                    args.event_id,
                    args.participant_id,
                    args.author_id,
                    args.message,
                    args.commitment,
                )
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    elif args.command == "merge-participants":
        try:
            result = merge_participants(
                engine,
                args.first_id,
                args.second_id,
                keep_representative_event_records=args.keep_representative_event_records,
            )
        except ValueError as exc:
            parser.error(str(exc))
    else:
        with engine.connect() as conn:
            result = query_result(conn, args)
    if result is None:
        parser.error("요청하신 기록을 찾을 수 없습니다.")
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


def query_result(conn, args):
    if args.command == "participant":
        return participant_detail(conn, email=args.email, participant_id=args.id)
    if args.command == "attendees":
        return event_attendees(conn, args.event_id)
    if args.command == "merge-candidates":
        return merge_candidates(conn)
    if args.command == "survey-contact-check":
        return contact_check_queue(conn, args.event_id)
    if args.command == "contact-review":
        return contact_review_queue(conn, args.event_id)
    return event_summary(conn, args.event_id)


if __name__ == "__main__":
    main()
