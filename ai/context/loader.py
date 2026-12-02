"""가상데이터 → ParticipantContext / Article 어댑터.

실제 서비스에서는 A의 ingestion(표준화·동일인 식별) 결과를 API로 받습니다.
이 모듈은 그 전까지 B가 가상데이터로 개발·평가하기 위한 임시 어댑터입니다.
행사마다 다른 열 이름은 HEADER_ALIASES 로 맞춥니다. 새 양식의 열 이름이 들어오면 여기에 별칭만 추가하면 됩니다.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from pathlib import Path

import openpyxl

from ai.schemas.interest import Article, ParticipantContext, SurveyAnswer

HEADER_ALIASES = {
    "name": ["이름", "성함", "신청자명"],
    "company": ["회사", "소속", "회사명"],
    "job_title": ["직함", "직책", "직급/직책"],
    "email": ["이메일", "메일 주소", "E-mail", "email"],
    "pre_event_question": ["사전 질문", "궁금한 점", "질문사항"],
    "attended": ["참석", "출석여부", "출석"],
    "marketing_consent": ["마케팅 수신 동의", "뉴스레터 수신", "수신동의 여부"],
}
YES = {"참석", "출석", "o", "y", "예", "동의", "yes", "true"}
NO = {"불참", "결석", "x", "n", "아니오", "미동의", "no", "false"}


def _norm_email(v) -> str:
    return str(v or "").strip().lower()


def _yn(v):
    s = str(v or "").strip().lower()
    if s in YES:
        return True
    if s in NO:
        return False
    return None


def _to_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()


def _rows(path: Path, sheet: str | int = 0):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet] if isinstance(sheet, str) else wb.worksheets[sheet]
    rows = list(ws.iter_rows(values_only=True))
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    return [dict(zip(header, r)) for r in rows[1:] if any(c is not None for c in r)]


def _pick(row: dict, field: str):
    for alias in HEADER_ALIASES[field]:
        if alias in row:
            return row[alias]
    return None


def participant_id_for(email: str) -> str:
    """정규화 이메일 기반 임시 ID (A의 UUID 발급 전까지 사용)."""
    return "P-" + hashlib.sha1(_norm_email(email).encode()).hexdigest()[:10]


def load_events(data_dir: Path) -> dict[str, dict]:
    out = {}
    for r in _rows(next(data_dir.glob("00_행사목록*.xlsx"))):
        out[r["행사 ID"]] = {"name": r["행사명"], "type": r["유형"], "date": _to_date(r["개최일"])}
    return out


def load_articles(data_dir: Path) -> list[Article]:
    arts = []
    for r in _rows(next(data_dir.glob("03_발행글목록*.xlsx"))):
        arts.append(Article(
            article_id=f"A{int(r['번호']):02d}", published_at=_to_date(r["발행일"]), channel=r["채널"],
            title=str(r["제목"]).strip(), topic=str(r["주제"]).strip(), audience=str(r["대상 독자"]).strip(),
            url=str(r["링크"] or ""),
        ))
    return arts


def load_surveys(data_dir: Path) -> dict[tuple[str, str], SurveyAnswer]:
    """(행사 ID, 정규화 이메일) → 설문. 이메일이 없는 응답은 연결하지 않는다(A의 확인 목록 대상)."""
    out = {}
    intent = {"예": "yes", "검토 중": "considering", "아니오": "no"}
    for i, r in enumerate(_rows(next(data_dir.glob("02_만족도설문*.xlsx")), "응답"), start=1):
        email = _norm_email(r.get("Q8 이메일"))
        if not email or email == "none":
            continue
        out[(r["행사 ID"], email)] = SurveyAnswer(
            response_id=f"S{i:03d}",
            desired_topic=(str(r["Q5 듣고 싶은 주제"]).strip() if r.get("Q5 듣고 싶은 주제") else None),
            helpful_content=(str(r["Q4 도움이 된 내용"]).strip() if r.get("Q4 도움이 된 내용") else None),
            adoption_intent=intent.get(str(r.get("Q6 도입 검토") or "").strip()),
            contact_requested=_yn(r.get("Q7 연락 희망")),
        )
    return out


def load_contact_records(data_dir: Path) -> list[dict]:
    """04 후속 연락 기록 (행사 ID·이름·회사로만 연결 가능, 확정 연결은 A 담당)."""
    out = []
    for r in _rows(next(data_dir.glob("04_후속연락기록*.xlsx"))):
        out.append({"event_id": r["행사 ID"], "name": str(r["이름"]).strip(), "company": str(r["회사"]).strip(),
                    "contacted_at": _to_date(r["연락일"]).isoformat(), "method": r["방법"], "memo": r["메모"],
                    "result": r["결과"]})
    return out


def load_participants(data_dir: Path) -> list[ParticipantContext]:
    events = load_events(data_dir)
    surveys = load_surveys(data_dir)
    out: list[ParticipantContext] = []
    for path in sorted(data_dir.glob("01_참가자명단_*.xlsx")):
        event_id = re.search(r"_(E\d+)_", path.name).group(1)
        ev = events[event_id]
        for r in _rows(path):
            email = _norm_email(_pick(r, "email"))
            q = _pick(r, "pre_event_question")
            out.append(ParticipantContext(
                participant_id=participant_id_for(email), event_id=event_id, event_name=ev["name"],
                event_type=ev["type"], event_date=ev["date"], name=str(_pick(r, "name") or "").strip(),
                email=email, company=str(_pick(r, "company") or "").strip(),
                job_title=(str(_pick(r, "job_title")).strip() if _pick(r, "job_title") else None),
                attended=_yn(_pick(r, "attended")), marketing_consent=_yn(_pick(r, "marketing_consent")),
                pre_event_question=(str(q).strip() if q and str(q).strip() else None),
                survey=surveys.get((event_id, email)),
            ))
    return out
