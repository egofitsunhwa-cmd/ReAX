from app.db.schema import (
    consent_records,
    event_participations,
    events,
    historical_contacts,
    participant_aliases,
    participant_email_aliases,
    participants,
    survey_responses,
)
from app.modules.interactions.records import participant_interactions
from sqlalchemy import and_, func, or_, select


def _event_summary_query():
    attendance = event_participations.c.attendance_status
    counts = [func.count(event_participations.c.participation_id).label("applications")]
    counts.extend(
        func.count().filter(attendance == status).label(status)
        for status in ("attended", "absent", "unknown")
    )
    return (
        select(events, *counts)
        .outerjoin(
            event_participations,
            events.c.event_id == event_participations.c.event_id,
        )
        .group_by(events.c.event_id)
    )


def event_summaries(conn):
    query = _event_summary_query().order_by(
        events.c.event_date.desc(), events.c.event_id
    )
    return [dict(row) for row in conn.execute(query).mappings()]


def event_summary(conn, event_id):
    query = _event_summary_query().where(events.c.event_id == event_id)
    event = conn.execute(query).mappings().one_or_none()
    return dict(event) if event is not None else None


def event_attendees(conn, event_id):
    rows = conn.execute(
        select(participants.c.participant_id, participants.c.name, participants.c.email)
        .join(event_participations)
        .where(
            event_participations.c.event_id == event_id,
            event_participations.c.attendance_status == "attended",
        )
        .order_by(participants.c.normalized_email)
    ).mappings()
    return [dict(row) for row in rows]


def participant_list(conn):
    """참가자별 참여 이력, 현재 동의, 최근 과거 연락을 이메일 순으로 반환합니다."""
    history = {}
    for row in conn.execute(
        select(
            event_participations.c.participant_id,
            event_participations.c.event_id,
            event_participations.c.attendance_status,
            consent_records.c.consent_status,
        )
        .join(events, events.c.event_id == event_participations.c.event_id)
        .outerjoin(
            consent_records,
            and_(
                consent_records.c.event_id == event_participations.c.event_id,
                consent_records.c.participant_id
                == event_participations.c.participant_id,
            ),
        )
        # 상세 조회의 현재 동의와 같은 순서(가장 최근 행사 먼저)
        .order_by(events.c.event_date.desc(), events.c.event_id)
    ).mappings():
        history.setdefault(row["participant_id"], []).append(row)

    contacts = historical_contacts.c
    latest_contacts = {
        row["participant_id"]: row
        for row in conn.execute(
            select(contacts.participant_id, contacts.contact_date, contacts.method)
            .where(contacts.participant_id.is_not(None))
            .order_by(contacts.contact_date, contacts.source_key)
        ).mappings()
    }

    result = []
    for profile in conn.execute(
        select(participants).order_by(participants.c.normalized_email)
    ).mappings():
        rows = history.get(profile["participant_id"], [])
        contact = latest_contacts.get(profile["participant_id"])
        result.append(
            {
                **profile,
                "current_consent": rows[0]["consent_status"] if rows else None,
                "consent_conflict": len(
                    {row["consent_status"] for row in rows} & {"opted_in", "opted_out"}
                )
                > 1,
                "participations": [dict(row) for row in rows],
                "last_contact": dict(contact) if contact is not None else None,
            }
        )
    return result


def participant_detail(conn, *, email=None, participant_id=None):
    if email is not None:
        normalized_email = email.strip().lower()
        alias = (
            select(participant_email_aliases.c.participant_id)
            .where(participant_email_aliases.c.normalized_email == normalized_email)
            .scalar_subquery()
        )
        condition = or_(
            participants.c.normalized_email == normalized_email,
            participants.c.participant_id == alias,
        )
    else:
        canonical = (
            select(participant_aliases.c.participant_id)
            .where(participant_aliases.c.previous_participant_id == participant_id)
            .scalar_subquery()
        )
        condition = participants.c.participant_id == func.coalesce(
            canonical, participant_id
        )
    profile = (
        conn.execute(select(participants).where(condition)).mappings().one_or_none()
    )
    if profile is None:
        return None

    history = (
        conn.execute(
            select(
                event_participations,
                events.c.name.label("event_name"),
                events.c.event_date,
                consent_records.c.consent_status,
                consent_records.c.raw_value.label("consent_raw_value"),
            )
            .join(events, events.c.event_id == event_participations.c.event_id)
            .outerjoin(
                consent_records,
                and_(
                    consent_records.c.event_id == event_participations.c.event_id,
                    consent_records.c.participant_id
                    == event_participations.c.participant_id,
                ),
            )
            .where(event_participations.c.participant_id == profile["participant_id"])
            .order_by(events.c.event_date.desc(), events.c.event_id)
        )
        .mappings()
        .all()
    )
    responses = conn.execute(
        select(
            survey_responses.c.response_id,
            survey_responses.c.event_id,
            survey_responses.c.responded_at,
            survey_responses.c.desired_topic,
            survey_responses.c.adoption_intent,
            survey_responses.c.contact_requested,
        )
        .where(survey_responses.c.participant_id == profile["participant_id"])
        .order_by(
            survey_responses.c.responded_at.desc(), survey_responses.c.response_id
        )
    ).mappings()
    latest = history[0] if history else None
    merged_profile_count = conn.scalar(
        select(func.count()).where(
            participant_aliases.c.participant_id == profile["participant_id"]
        )
    )
    return {
        **profile,
        "merged_profile_count": merged_profile_count,
        "current_consent": latest["consent_status"] if latest else None,
        "consent_conflict": len(
            {row["consent_status"] for row in history} & {"opted_in", "opted_out"}
        )
        > 1,
        "consent_event_id": latest["event_id"] if latest else None,
        "participations": [dict(row) for row in history],
        "survey_responses": [dict(row) for row in responses],
        **participant_interactions(conn, profile["participant_id"]),
    }
