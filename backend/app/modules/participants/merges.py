from itertools import combinations

from app.db.schema import (
    consent_records,
    event_participations,
    field_notes,
    historical_contacts,
    participant_aliases,
    participant_email_aliases,
    participants,
    survey_responses,
)
from sqlalchemy import select


def lock_participants(conn):
    conn.exec_driver_sql("LOCK TABLE participants IN SHARE ROW EXCLUSIVE MODE")


def merge_candidates(conn):
    rows = conn.execute(
        select(
            participants.c.participant_id,
            participants.c.name,
            participants.c.company_name_normalized,
            participants.c.email,
        )
        .where(participants.c.company_name_normalized.is_not(None))
        .order_by(
            participants.c.name,
            participants.c.company_name_normalized,
            participants.c.email,
        )
    ).mappings()
    groups = {}
    for row in rows:
        key = row["name"], row["company_name_normalized"]
        groups.setdefault(key, []).append(dict(row))
    return [
        {"status": "확인 필요", "participants": list(pair)}
        for group in groups.values()
        for pair in combinations(group, 2)
    ]


class MergeCandidateNotFound(ValueError):
    pass


class InvalidMergeCandidate(ValueError):
    pass


class OverlappingEventRecords(ValueError):
    def __init__(self, event_id, representative_id):
        self.event_id = event_id
        self.representative_id = representative_id
        super().__init__(
            f"{event_id}: 같은 행사 이력이 있습니다. 대표 프로필의 참석·질문·동의 기록을 "
            "유지할지 확인해 주세요."
        )


def merge_participants(
    engine, first_id, second_id, *, keep_representative_event_records=False
):
    if first_id == second_id:
        raise InvalidMergeCandidate("서로 다른 두 참가자 ID가 필요합니다.")
    with engine.begin() as conn:
        lock_participants(conn)
        profiles = (
            conn.execute(
                select(participants)
                .where(participants.c.participant_id.in_([first_id, second_id]))
                .order_by(
                    participants.c.updated_at.desc(), participants.c.participant_id
                )
            )
            .mappings()
            .all()
        )
        if len(profiles) != 2:
            raise MergeCandidateNotFound("두 참가자 프로필을 모두 찾을 수 없습니다.")
        keeper, previous = profiles
        company = keeper["company_name_normalized"]
        if (
            not company
            or previous["company_name_normalized"] != company
            or previous["name"] != keeper["name"]
        ):
            raise InvalidMergeCandidate(
                "이름과 정규화 회사명이 일치하는 후보만 병합할 수 있습니다."
            )
        keeper_id, previous_id = keeper["participant_id"], previous["participant_id"]
        _move_event_records(
            conn, keeper_id, previous_id, keep_representative_event_records
        )
        for table in (
            participant_aliases,
            participant_email_aliases,
            historical_contacts,
            field_notes,
        ):
            conn.execute(
                table.update()
                .where(table.c.participant_id == previous_id)
                .values(participant_id=keeper_id)
            )
        conn.execute(
            participant_aliases.insert().values(
                previous_participant_id=previous_id, participant_id=keeper_id
            )
        )
        conn.execute(
            participant_email_aliases.insert().values(
                normalized_email=previous["normalized_email"], participant_id=keeper_id
            )
        )
        conn.execute(
            participants.delete().where(participants.c.participant_id == previous_id)
        )
    return {"participant_id": keeper_id, "previous_participant_id": previous_id}


def _move_event_records(
    conn, keeper_id, previous_id, keep_representative_event_records
):
    participation = event_participations.c
    consent = consent_records.c
    survey = survey_responses.c
    event_ids = (
        conn.execute(
            select(participation.event_id).where(
                participation.participant_id == previous_id
            )
        )
        .scalars()
        .all()
    )
    for event_id in event_ids:
        previous_event = (
            participation.event_id == event_id,
            participation.participant_id == previous_id,
        )
        keeper_event = (
            participation.event_id == event_id,
            participation.participant_id == keeper_id,
        )
        overlapping_event = (
            conn.execute(
                select(participation.participation_id).where(*keeper_event)
            ).scalar_one_or_none()
            is not None
        )
        if overlapping_event and not keep_representative_event_records:
            raise OverlappingEventRecords(event_id, keeper_id)
        response_ids = (
            conn.execute(
                survey_responses.update()
                .where(
                    survey.event_id == event_id, survey.participant_id == previous_id
                )
                .values(participant_id=None)
                .returning(survey.response_id)
            )
            .scalars()
            .all()
        )
        old_consent = (
            conn.execute(
                consent_records.delete()
                .where(
                    consent.event_id == event_id, consent.participant_id == previous_id
                )
                .returning(consent.consent_status, consent.raw_value)
            )
            .mappings()
            .one_or_none()
        )
        if overlapping_event:
            conn.execute(event_participations.delete().where(*previous_event))
        else:
            conn.execute(
                event_participations.update()
                .where(*previous_event)
                .values(participant_id=keeper_id)
            )
            if old_consent is not None:
                conn.execute(
                    consent_records.insert().values(
                        event_id=event_id, participant_id=keeper_id, **old_consent
                    )
                )
        if response_ids:
            conn.execute(
                survey_responses.update()
                .where(survey.response_id.in_(response_ids))
                .values(participant_id=keeper_id)
            )
