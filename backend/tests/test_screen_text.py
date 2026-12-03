"""화면으로 내보내는 글에서 요구사항 번호 괄호 빼기 (C 한지원)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]

from app.workflows.screen_text import clean, clean_all  # noqa: E402


def test_clean_removes_requirement_numbers_only():
    assert clean("답변 근거가 없어 담당자 답변 필요 (FR-053·197)") == "답변 근거가 없어 담당자 답변 필요"
    assert clean("발표 자료 링크 제외: 강사의 공유 승인 전 (FR-060) — 승인되면 초안을 다시 만든다") == \
        "발표 자료 링크 제외: 강사의 공유 승인 전 — 승인되면 초안을 다시 만든다"
    assert clean("… → 승인 지연 (FR-063, 정책 §6)") == "… → 승인 지연 (정책 §6)"
    assert clean("기한 지남 (행사 후 7일이 지나 새로 만들지 않음, FR-070)") == "기한 지남 (행사 후 7일이 지나 새로 만들지 않음)"
    assert clean("이번 회차에 맞는 글이 없음 → 회차 제외 (FR-080)") == "이번 회차에 맞는 글이 없음 → 회차 제외"
    assert clean("대표·임원 (정책 §4)") == "대표·임원 (정책 §4)"
    assert clean(None) is None
    assert clean_all(["a (FR-1)", "b"]) == ["a", "b"] and clean_all(None) == []
