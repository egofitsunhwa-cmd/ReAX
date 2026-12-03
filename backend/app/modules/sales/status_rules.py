"""영업 상태 규칙 — C(한지원) FR-141·143·214, 권한정책 v0.9 5.3 (2026-12-02 결정).

상태 이름은 B의 HANDOFF_STATUSES 를 그대로 쓰고, 여기서는 규칙만 더한다.
- 상태는 영업팀이 바꾼다. '영업팀 요청'만 매니저·본부장이 붙인다 (FR-214).
- 종료할 때는 이유, 보류할 때는 다시 연락할 날이 꼭 있어야 한다. 보류한 건은 그날 영업팀 할 일에 다시 올라온다.
- 견적 요청·미팅 확정이 되면 문의 실적(FR-145)에 고객당 한 번 자동으로 센다.
- 모든 변경은 이력(누가·언제·이전→새)으로 남긴다.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.sales.c_models import INQUIRY_STATUSES, SalesInquiry, SalesStatusChange
from app.modules.sales.models import SalesHandoff, SalesResult
from app.security.models import UserAccount

TEAM_ROLES = ("ops", "head")


REQUESTABLE = ("인계 대기",)   # '영업팀 요청'을 붙일 수 있는 상태 — 영업팀이 아직 손대지 않은 건 (기한 초과 포함)


NEEDS_FOLLOW_UP = ("회신 없음", "다음 분기 재연락")   # 다시 연락할 날이 꼭 있어야 하는 결과 (플로우 점검 12-03: 회신 없음이 끝난 일로 사라지지 않게)


def check(new_status: str, note: Optional[str], follow_up_date: Optional[date], role: str, today: date,
          current: Optional[str] = None, outcome: Optional[str] = None) -> None:
    if new_status == "영업팀 요청":
        if role not in TEAM_ROLES:
            raise PermissionError("'영업팀 요청'은 운영 매니저·본부장만 설정할 수 있습니다")
        # 영업팀이 이미 진행 중인 건(연락 완료·미팅 확정 등)을 덮어쓰지 않는다 (플로우 점검 12-03)
        if current is not None and current not in REQUESTABLE:
            raise ValueError(f"'영업팀 요청'은 아직 영업팀이 손대지 않은 '인계 대기' 건에만 보낼 수 있습니다 (지금 상태: {current})")
        return
    if role != "sales":
        raise PermissionError("영업 상태는 영업팀이 바꿉니다. 매니저·본부장은 '영업팀 요청'만 붙일 수 있습니다")
    if new_status == "종료" and not (note or "").strip():
        raise ValueError("종료하는 이유를 적어 주십시오")
    if new_status == "보류" and not follow_up_date:
        raise ValueError("보류할 때는 다시 연락할 날을 적어 주십시오")
    if outcome in NEEDS_FOLLOW_UP and not follow_up_date:
        raise ValueError(f"'{outcome}'이면 다시 연락할 날을 적어 주십시오")
    if follow_up_date and new_status != "종료" and follow_up_date < today:
        raise ValueError("다시 연락할 날은 오늘이나 그 뒤여야 합니다")


def record(db: Session, h: SalesHandoff, old_status: str, new_status: str, *, note: Optional[str],
           follow_up_date: Optional[date], actor: str, role: str, on: date) -> None:
    """이력 한 줄 + (견적 요청·미팅 확정이면) 문의 실적. 커밋은 부르는 쪽에서."""
    db.add(SalesStatusChange(handoff_id=h.id, from_status=old_status, to_status=new_status, note=note,
                             follow_up_date=follow_up_date if new_status != "종료" else None,  # 보류뿐 아니라 회신 없음·견적·미팅의 다음 할 일 날짜도
                             changed_by=actor, changed_role=role))
    if new_status in INQUIRY_STATUSES:
        exists = db.scalar(select(SalesInquiry.id).where(SalesInquiry.participant_id == h.participant_id))
        if exists is None:
            db.add(SalesInquiry(participant_id=h.participant_id, handoff_id=h.id, inquiry_type=new_status,
                                inquiry_date=on, recorded_by=actor))
            db.flush()


def history(db: Session, handoff_id: int) -> list[dict]:
    people = names(db)
    return [{"from": c.from_status, "to": c.to_status, "note": c.note,
             "follow_up_date": c.follow_up_date.isoformat() if c.follow_up_date else None,
             "changed_by": people.get(c.changed_by, c.changed_by), "changed_role": c.changed_role, "changed_at": c.changed_at.isoformat()}
            for c in db.scalars(select(SalesStatusChange).where(SalesStatusChange.handoff_id == handoff_id)
                                .order_by(SalesStatusChange.id))]


def follow_ups(db: Session) -> list[tuple[SalesHandoff, date]]:
    """다시 연락할 날이 잡힌 건 전부 (오늘까지 + 예정) — 영업팀 할 일 (FR-141 ④, 플로우 점검 12-03).
    종료되지 않았고, 마지막 상태 기록에 다시 연락할 날이 있는 건. 보류뿐 아니라 회신 없음(연락 완료)·견적 요청·미팅 확정의
    다음 할 일 날짜도 포함한다. 그 뒤에 결과를 다시 남기면(날짜 없이) 목록에서 빠진다."""
    out = []
    for hid, d in _next_dates(db).items():
        h = db.get(SalesHandoff, hid)
        if h is not None and h.status != "종료":
            out.append((h, d))
    return sorted(out, key=lambda x: x[1])


def follow_ups_due(db: Session, on: date) -> list[tuple[SalesHandoff, date]]:
    """다시 연락할 날이 된 건 (오늘까지) — 상단 알림 '다시 연락 필요'."""
    return [(h, d) for h, d in follow_ups(db) if d <= on]


def _next_dates(db: Session) -> dict[int, date]:
    """인계 건마다 마지막 상태 기록의 다시 연락할 날 (없으면 빠짐)."""
    last: dict[int, Optional[date]] = {}
    for hid, d in db.execute(select(SalesStatusChange.handoff_id, SalesStatusChange.follow_up_date)
                             .order_by(SalesStatusChange.id)):
        last[hid] = d
    return {hid: d for hid, d in last.items() if d}


def next_contact(db: Optional[Session], h: SalesHandoff) -> Optional[str]:
    """목록의 기한 칸에 보일 다시 연락할 날 (종료 건은 없음)."""
    if db is None or h.status == "종료":
        return None
    d = db.scalar(select(SalesStatusChange.follow_up_date).where(SalesStatusChange.handoff_id == h.id)
                  .order_by(SalesStatusChange.id.desc()).limit(1))
    return d.isoformat() if d else None


EVENT_TEAM_RESULT_FIELDS = ("id", "outcome", "status_after", "contacted_at", "recorded_by", "recorded_at")


def event_team_view(result: dict) -> dict:
    """FR-144 행사팀(매니저·본부장)에게 보이는 연락 결과 — 결과 종류·상태·날짜·누가만. 메모·약속·방법은 영업팀만."""
    return {k: result[k] for k in EVENT_TEAM_RESULT_FIELDS}


def last_changed(db: Optional[Session], handoff_id: int) -> Optional[str]:
    """마지막으로 상태를 바꾼 때 (행사 쪽 공유: 상태·마지막으로 바꾼 날·한 줄 메모)."""
    if db is None:
        return None
    at = db.scalar(select(SalesStatusChange.changed_at).where(SalesStatusChange.handoff_id == handoff_id)
                   .order_by(SalesStatusChange.id.desc()))
    return at.isoformat() if at else None


# ---------------------------------------------------------------- 화면에 보이는 글 (화면 점검 12-03 마무리)
FR_TAG = re.compile(r"\s*\(FR-[^)]*\)")   # "(FR-127)", "(FR-132, 요구사항 밖 추가)" 같은 요구사항 번호 괄호
RESULT_NEW_DAYS = 7                                        # 영업 결과 도착 = 결과가 입력된 지 7일 안


def names(db: Optional[Session]) -> dict[str, str]:
    """로그인 아이디 → 이름 (sales.park → 박영업). 계정이 없으면 아이디 그대로."""
    if db is None:
        return {}
    return dict(db.execute(select(UserAccount.login_id, UserAccount.display_name)).all())


def who(db: Optional[Session], login_id: Optional[str]) -> Optional[str]:
    return names(db).get(login_id, login_id) if login_id else login_id


def shown_basis(db: Optional[Session], basis: Optional[list]) -> Optional[list]:
    """인계 근거를 화면에 낼 때: 요구사항 번호를 빼고, 괄호 안 로그인 아이디를 이름으로 바꾼다.
    저장된 전달 묶음(packet)은 그대로 두고 내보낼 때만 바꾼다 — 이미 만들어진 인계 건에도 똑같이 적용된다."""
    if not basis:
        return basis
    people = names(db)
    out = []
    for b in basis:
        b = FR_TAG.sub("", str(b))
        for login, name in people.items():
            b = b.replace(f"({login})", f"({name})")
        out.append(b)
    return out


def _since() -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=RESULT_NEW_DAYS)


def result_new(db: Optional[Session], handoff_id: int) -> bool:
    """최근 RESULT_NEW_DAYS 일 안에 연락 결과가 입력된 건 — 매니저 '영업 결과 도착' 알림."""
    if db is None:
        return False
    return db.scalar(select(SalesResult.id).where(SalesResult.handoff_id == handoff_id,
                                                  SalesResult.recorded_at >= _since()).limit(1)) is not None


def results_new_count(db: Session) -> int:
    return len(set(db.scalars(select(SalesResult.handoff_id).where(SalesResult.recorded_at >= _since()))))


# ---------------------------------------------------------------- 옛 임시 규칙 값 (플로우 점검 12-03)
def is_old_priority(priority: Optional[str]) -> bool:
    """B 임시 규칙(provisional)이 남긴 high/medium 같은 값 — 확정 규칙은 '1순위'~'5순위'."""
    return not str(priority or "").endswith("순위")


def shown_lead(db: Optional[Session], h: SalesHandoff) -> tuple[str, list, Optional[list]]:
    """(우선순위, 리드 유형, 인계 근거) — 화면에 낼 값.
    옛 임시 규칙으로 만든 건(high/medium)은 확정 규칙(lead_rules)으로 다시 판정해 보여 준다. 저장된 값은 바꾸지 않는다.
    확정 규칙으로는 어느 조건에도 안 걸리면 가장 낮은 순위로 두고 옛 유형·근거를 그대로 보인다."""
    from app.rules import lead_rules
    p = h.packet or {}
    if db is None or not is_old_priority(h.priority):
        return h.priority, h.lead_types, p.get("인계 근거")
    cache = db.info.setdefault("c_regrade", {})
    if h.id not in cache:
        from app.modules.participants.b_view import ParticipantView
        from app.modules.sales.leads import _decide
        src = db.info.get("c_view")
        if src is None:
            src = db.info["c_view"] = ParticipantView(db.connection())
        out = (lead_rules.priority_label(lead_rules.LOWEST_RANK), h.lead_types, p.get("인계 근거"))
        ctx = src.get(str(h.participant_id), h.event_id)
        if ctx is not None:
            _, dec = _decide(db, src, ctx)
            if dec.rank:
                lead_rules.keep_handover(h, dec)       # 매니저 판단·영업팀이 맡음 표시는 남긴다 (h 는 바꾸지 않음)
                out = (dec.priority, dec.lead_types, dec.reasons)
        cache[h.id] = out
    return cache[h.id]


def sort_shown(db: Optional[Session], rows: list[SalesHandoff]) -> list[SalesHandoff]:
    """화면에 낼 우선순위(1~5순위) → 기한 순. 옛 값이 맨 뒤로 밀리지 않게."""
    from app.rules import lead_rules
    return sorted(rows, key=lambda h: (lead_rules.rank_of(shown_lead(db, h)[0]), h.due_date or date.max))
