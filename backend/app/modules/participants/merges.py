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
    metadata,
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
        _check_downstream_overlap(conn, keeper_id, previous_id)
        _move_event_records(
            conn, keeper_id, previous_id, keep_representative_event_records
        )
        _move_downstream_records(conn, keeper_id, previous_id)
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


# 병합하는 사람을 가리키는 B(메일·관심사)·C(영업) 쪽 테이블. 이 테이블은 배포에 따라 없을 수도 있어 이름으로 찾는다.
_FREE_TABLES = ("drafts", "content_deliveries")                  # 참가자당 한 건이라는 제약이 없어 그대로 옮긴다
_EVENT_UNIQUE = ("interest_records",)                             # (참가자, 행사)마다 한 건
_PERSON_UNIQUE = ("sales_inquiries",)                             # 참가자마다 한 건


def _table(name):
    return metadata.tables.get(name)


def _check_downstream_overlap(conn, keeper_id, previous_id):
    """영업 인계·영업 문의는 사람마다(또는 행사마다) 한 건이라 겹치면 어느 쪽을 남길지 사람이 정해야 한다.
    영업 결과·상태 이력이 딸려 있어 자동으로 지우지 않고 병합을 막는다 (아무것도 바뀌지 않음)."""
    handoffs, inquiries = _table("sales_handoffs"), _table("sales_inquiries")
    if handoffs is not None:
        keeper_events = set(conn.execute(select(handoffs.c.event_id).where(handoffs.c.participant_id == keeper_id)).scalars())
        clash = [e for e in conn.execute(select(handoffs.c.event_id).where(handoffs.c.participant_id == previous_id)).scalars() if e in keeper_events]
        if clash:
            raise InvalidMergeCandidate(
                f"두 프로필 모두 {', '.join(sorted(clash))} 영업 인계 건이 있어 병합할 수 없습니다. 영업 인계를 먼저 하나로 정리해 주세요."
            )
    if inquiries is not None:
        has = lambda pid: conn.execute(select(inquiries.c.participant_id).where(inquiries.c.participant_id == pid)).first() is not None
        if has(keeper_id) and has(previous_id):
            raise InvalidMergeCandidate("두 프로필 모두 영업 문의 기록이 있어 병합할 수 없습니다. 영업 문의를 먼저 정리해 주세요.")


def _move_downstream_records(conn, keeper_id, previous_id):
    for name in _FREE_TABLES + _PERSON_UNIQUE + ("sales_handoffs",):
        t = _table(name)
        if t is not None:
            conn.execute(t.update().where(t.c.participant_id == previous_id).values(participant_id=keeper_id))
    # 관심사 결과: 같은 행사에 둘 다 있으면 대표 프로필 것을 남기고 다른 쪽은 수정 이력과 함께 지운다
    for name in _EVENT_UNIQUE:
        t = _table(name)
        if t is None:
            continue
        keeper_events = set(conn.execute(select(t.c.event_id).where(t.c.participant_id == keeper_id)).scalars())
        for row in conn.execute(select(t.c.id, t.c.event_id).where(t.c.participant_id == previous_id)).all():
            if row.event_id in keeper_events:
                edits = _table("interest_edits")
                if edits is not None:
                    conn.execute(edits.delete().where(edits.c.record_id == row.id))
                conn.execute(t.delete().where(t.c.id == row.id))
            else:
                conn.execute(t.update().where(t.c.id == row.id).values(participant_id=keeper_id))
    # 누적 프로필은 합쳐진 이력으로 다시 분석해야 하므로 두 사람 것을 모두 비운다 (다음 분석에서 새로 만들어짐)
    profiles = _table("interest_profiles")
    if profiles is not None:
        conn.execute(profiles.delete().where(profiles.c.participant_id.in_([keeper_id, previous_id])))
