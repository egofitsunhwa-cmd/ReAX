from app.db.schema import survey_responses
from sqlalchemy import and_, not_, select


def unlinked_responses(conn):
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
