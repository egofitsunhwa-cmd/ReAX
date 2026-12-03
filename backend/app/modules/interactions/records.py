from uuid import uuid4

from app.db.schema import (
    event_participations,
    field_notes,
    historical_contacts,
    participant_aliases,
    participants,
)
from app.modules.participants.merges import lock_participants
from sqlalchemy import select


def contact_candidates(conn, event_id, name, company):
    if not company:
        return []
    rows = conn.execute(
        select(
            participants.c.participant_id,
            participants.c.name,
            participants.c.company_name_raw,
        )
        .join(event_participations)
        .where(
            event_participations.c.event_id == event_id,
            participants.c.name == name,
            participants.c.company_name_normalized == company,
        )
        .order_by(participants.c.participant_id)
    ).mappings()
    return [dict(row) for row in rows]


def contact_review_queue(conn, event_id=None):
    query = select(historical_contacts).where(
        historical_contacts.c.participant_id.is_(None)
    )
    if event_id is not None:
        query = query.where(historical_contacts.c.event_id == event_id)
    records = conn.execute(
        query.order_by(
            historical_contacts.c.contact_date, historical_contacts.c.contact_id
        )
    ).mappings()
    return [
        {
            **record,
            "status": "확인 필요",
            "candidates": contact_candidates(
                conn,
                record["event_id"],
                record["source_name"],
                record["normalized_company"],
            ),
        }
        for record in records
    ]


class FieldNoteParticipantNotFound(ValueError):
    pass


def add_field_note(
    engine, event_id, participant_id, author_id, message, commitment=None
):
    author_id, message = author_id.strip(), message.strip()
    if not author_id or not message:
        raise ValueError("작성자 ID와 메모 본문은 필수입니다.")
    with engine.begin() as conn:
        lock_participants(conn)
        representative_id = conn.scalar(
            select(participant_aliases.c.participant_id).where(
                participant_aliases.c.previous_participant_id == participant_id
            )
        )
        participant_id = representative_id or participant_id
        participation_id = conn.scalar(
            select(event_participations.c.participation_id).where(
                event_participations.c.event_id == event_id,
                event_participations.c.participant_id == participant_id,
            )
        )
        if participation_id is None:
            raise FieldNoteParticipantNotFound(
                "해당 행사에 등록된 참가자 ID가 필요합니다."
            )
        note = (
            conn.execute(
                field_notes.insert()
                .values(
                    note_id=uuid4(),
                    event_id=event_id,
                    participant_id=participant_id,
                    author_id=author_id,
                    message=message,
                    commitment=commitment,
                )
                .returning(field_notes)
            )
            .mappings()
            .one()
        )
        return dict(note)


def update_field_note(conn, note_id, message):
    return conn.execute(
        field_notes.update()
        .where(field_notes.c.note_id == note_id)
        .values(message=message)
        .returning(field_notes)
    ).mappings().one_or_none()


def recent_field_notes(conn, limit=5):
    """참가자 구분 없이 가장 최근에 쓴 현장 메모를 최신순으로 반환합니다."""
    rows = conn.execute(
        select(
            field_notes.c.note_id,
            field_notes.c.event_id,
            field_notes.c.participant_id,
            participants.c.name.label("participant_name"),
            field_notes.c.author_id,
            field_notes.c.recorded_at,
            field_notes.c.message,
        )
        .join(participants, participants.c.participant_id == field_notes.c.participant_id)
        .order_by(field_notes.c.recorded_at.desc(), field_notes.c.note_id)
        .limit(limit)
    ).mappings()
    return [dict(row) for row in rows]


def participant_interactions(conn, participant_id):
    contacts = conn.execute(
        select(
            historical_contacts.c.contact_id,
            historical_contacts.c.event_id,
            historical_contacts.c.contact_date,
            historical_contacts.c.method,
            historical_contacts.c.message,
            historical_contacts.c.outcome,
            historical_contacts.c.author_id,
        )
        .where(historical_contacts.c.participant_id == participant_id)
        .order_by(
            historical_contacts.c.contact_date.desc(), historical_contacts.c.contact_id
        )
    ).mappings()
    notes = conn.execute(
        select(field_notes)
        .where(field_notes.c.participant_id == participant_id)
        .order_by(field_notes.c.recorded_at.desc(), field_notes.c.note_id)
    ).mappings()
    return {
        "historical_contacts": [dict(row) for row in contacts],
        "field_notes": [dict(row) for row in notes],
    }
