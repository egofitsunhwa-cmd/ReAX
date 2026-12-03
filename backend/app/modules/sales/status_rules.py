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


def check(new_status: str, note: Optional[str], follow_up_date: Optional[date], role: str, today: date,
          current: Optional[str] = None) -> None:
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
    if new_status == "보류":
        if not follow_up_date:
            raise ValueError("보류할 때는 다시 연락할 날을 적어 주십시오")
        if follow_up_date < today:
            raise ValueError("다시 연락할 날은 오늘이나 그 뒤여야 합니다")


def record(db: Session, h: SalesHandoff, old_status: str, new_status: str, *, note: Optional[str],
           follow_up_date: Optional[date], actor: str, role: str, on: date) -> None:
    """이력 한 줄 + (견적 요청·미팅 확정이면) 문의 실적. 커밋은 부르는 쪽에서."""
    db.add(SalesStatusChange(handoff_id=h.id, from_status=old_status, to_status=new_status, note=note,
                             follow_up_date=follow_up_date if new_status == "보류" else None,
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


def follow_ups_due(db: Session, on: date) -> list[tuple[SalesHandoff, date]]:
    """보류 중이고 다시 연락할 날이 된 건 — 영업팀 할 일 (FR-141 ④)."""
    out = []
    for h in db.scalars(select(SalesHandoff).where(SalesHandoff.status == "보류")):
        last = db.scalar(select(SalesStatusChange).where(SalesStatusChange.handoff_id == h.id,
                                                          SalesStatusChange.to_status == "보류")
                         .order_by(SalesStatusChange.id.desc()))
        if last and last.follow_up_date and last.follow_up_date <= on:
            out.append((h, last.follow_up_date))
    return sorted(out, key=lambda x: x[1])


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
