from app.db.schema import survey_responses
from app.ingestion.survey_import import resolve_participant
from app.modules.participants.merges import lock_participants
from sqlalchemy import and_, func, not_, or_, select


def unlinked_responses(conn, *, include_answers=False):
    """참가자에 연결되지 않은 응답 중 연락처 확인 대상을 뺀 목록."""
    responses = survey_responses.c
    contact_check = and_(
        responses.contact_requested.is_(True),
        responses.link_issue.is_not_distinct_from("missing_email"),
    )
    query = (
        select(
            responses.response_id,
            responses.event_id,
            responses.responded_at,
            responses.respondent_email,
            responses.link_issue,
        )
        .where(responses.participant_id.is_(None), not_(contact_check))
        .order_by(responses.responded_at, responses.response_id)
    )
    if include_answers:
        query = query.add_columns(responses.raw_answers)
    return [dict(row) for row in conn.execute(query).mappings()]


def contact_check_queue(conn, event_id=None):
    responses = survey_responses.c
    query = (
        select(
            responses.response_id,
            responses.event_id,
            responses.responded_at,
            responses.desired_topic,
            responses.adoption_intent,
            responses.source_type,
            responses.link_issue,
        )
        .where(
            responses.contact_requested.is_(True),
            responses.participant_id.is_(None),
            responses.link_issue == "missing_email",
        )
        .order_by(responses.responded_at, responses.response_id)
    )
    if event_id is not None:
        query = query.where(responses.event_id == event_id)
    return [
        {"status": "연락처 확인 필요", **row} for row in conn.execute(query).mappings()
    ]


def _managed_contact():
    responses = survey_responses.c
    return and_(
        responses.contact_requested.is_(True),
        or_(responses.link_issue == "missing_email", responses.contact_confirmed_at.is_not(None)),
    )


def managed_contact_checks(conn):
    responses = survey_responses.c
    query = select(
        responses.response_id, responses.event_id, responses.respondent_email, responses.contact_confirmed_at
    ).where(_managed_contact()).order_by(
        responses.contact_confirmed_at.asc().nulls_first(), responses.responded_at, responses.response_id
    )
    return conn.execute(query).mappings().all()


def update_contact_email(conn, response_id, email):
    responses = survey_responses.c
    lock_participants(conn)
    target = conn.execute(select(responses.event_id).where(
        responses.response_id == response_id, _managed_contact()
    ).with_for_update()).one_or_none()
    if target is None:
        return False
    normalized_email = email.lower()
    participant_id, issue = resolve_participant(conn, target.event_id, normalized_email)
    if issue == "invalid_email":
        raise ValueError("유효한 이메일 주소를 입력해 주세요.")
    conn.execute(survey_responses.update().where(responses.response_id == response_id).values(
        respondent_email=normalized_email,
        participant_id=participant_id,
        link_issue=issue,
        contact_confirmed_at=func.now(),
    ))
    return True
