"""분류 기준(data/reference/*.json) 로더와 간단한 텍스트 유사도.

분류 기준은 코드가 아닌 JSON에 둡니다. 새 주제·직함·확인된 질문은 JSON만 갱신하면 되고,
발행 글 목록이 바뀌면 대상 독자별 주제 분포를 다시 계산합니다.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ai.schemas.interest import Article

REF_DIR = Path(__file__).resolve().parents[2] / "data" / "reference"


def normalize_text(s: str) -> str:
    s = re.sub(r"[^\w\s가-힣]", " ", s or "")
    return re.sub(r"\s+", " ", s).strip().lower()


def _ngrams(s: str, n: int = 2) -> Counter:
    s = normalize_text(s).replace(" ", "")
    return Counter(s[i:i + n] for i in range(max(len(s) - n + 1, 0)))


def similarity(a: str, b: str) -> float:
    """글자 2-gram 코사인 유사도 (0~1). 의미 검색 대신 쓰는 가벼운 기준선."""
    va, vb = _ngrams(a), _ngrams(b)
    if not va or not vb:
        return 0.0
    dot = sum(va[k] * vb[k] for k in va)
    return dot / (math.sqrt(sum(v * v for v in va.values())) * math.sqrt(sum(v * v for v in vb.values())))


@dataclass
class Reference:
    topics: dict[str, dict]
    non_interest_topics: list[str]
    event_type_topics: dict[str, list[str]]
    adoption_keywords: dict[str, list[str]]
    title_audience: dict[str, str]
    executive_titles: list[str]
    known_questions: dict[str, dict]
    audience_topics: dict[str, list[tuple[str, float]]] = field(default_factory=dict)
    known_path: Path | None = None
    specificity_markers: list[str] = field(default_factory=list)
    dictionary_version: str = ""

    @property
    def topic_names(self) -> list[str]:
        return list(self.topics)

    def learn_audience_topics(self, articles: list[Article]) -> None:
        """발행 글 목록에서 대상 독자별 주제 비율을 계산한다 (직함 → 관심사 추정의 근거)."""
        bucket: dict[str, Counter] = defaultdict(Counter)
        for a in articles:
            if a.topic in self.topics:
                bucket[a.audience][a.topic] += 1
        self.audience_topics = {
            aud: [(t, c / sum(cnt.values())) for t, c in cnt.most_common()] for aud, cnt in bucket.items()
        }

    def save_known_question(self, question: str, topic: str, article_id: str | None, answer_status: str,
                            confirmed_by: str) -> None:
        """담당자가 확인한 질문을 캐시에 추가 (화면의 '확인' 동작에서 호출)."""
        self.known_questions[normalize_text(question)] = {
            "question": question, "topic": topic, "article_id": article_id,
            "answer_status": answer_status, "confirmed_by": confirmed_by,
        }
        if self.known_path:
            data = json.loads(self.known_path.read_text(encoding="utf-8"))
            data["questions"] = self.known_questions
            self.known_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_reference(ref_dir: Path = REF_DIR) -> Reference:
    tax = json.loads((ref_dir / "interest_taxonomy.json").read_text(encoding="utf-8"))
    titles = json.loads((ref_dir / "job_title_map.json").read_text(encoding="utf-8"))
    known_path = ref_dir / "known_questions.json"
    known = json.loads(known_path.read_text(encoding="utf-8")) if known_path.exists() else {"questions": {}}
    return Reference(
        topics=tax["topics"], non_interest_topics=tax.get("non_interest_topics", []),
        event_type_topics=tax.get("event_type_topics", {}), adoption_keywords=tax.get("adoption_signal_keywords", {}),
        title_audience=titles["titles"], executive_titles=titles.get("executive_titles", []),
        known_questions=known.get("questions", {}), known_path=known_path,
        specificity_markers=tax.get("specificity_markers", []), dictionary_version=tax.get("dictionary_version", tax.get("version", "")),
    )
