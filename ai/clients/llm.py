"""외부 LLM 연결 (NFR-002·009·026).

- API 키는 환경 변수로만 받는다 (클라이언트·저장소에 노출 금지).
  - OPENAI_API_KEY    → OpenAI 사용
  - ANTHROPIC_API_KEY → Anthropic 사용 (OPENAI_API_KEY 가 없을 때)
  - REAX_LLM_PROVIDER=openai|anthropic 으로 명시할 수도 있다.
- 저장소 최상위 .env 를 자동으로 읽는다 (이미 설정된 환경 변수가 우선). REAX_DISABLE_LLM=1 이면 LLM을 쓰지 않는다.
- 모델은 REAX_LLM_MODEL 로 교체할 수 있다 (모델 교체 가능성).
- 키가 없거나 호출이 실패하면 None 을 돌려주고, 에이전트는 규칙 결과 + 담당자 확인으로 처리한다 (NFR-019).
- 도구(tool)는 Anthropic 형식 {name, description, input_schema} 로 받고, OpenAI 호출 때 변환한다.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger(__name__)


def _load_dotenv() -> None:
    """저장소 최상위 .env 의 KEY=VALUE 를 환경 변수로 읽는다 (이미 설정된 값은 덮어쓰지 않음, 키는 로그에 남기지 않음)."""
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


_load_dotenv()
DEFAULT_MODELS = {"openai": "gpt-4.1-mini", "anthropic": "claude-haiku-5-5"}


def _pick_provider() -> Optional[str]:
    forced = os.getenv("REAX_LLM_PROVIDER", "").strip().lower()
    if forced in DEFAULT_MODELS:
        return forced
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None


class LLMClient:
    def __init__(self, model: Optional[str] = None, max_retries: int = 2):
        self.provider = _pick_provider()
        self.model = model or os.getenv("REAX_LLM_MODEL") or DEFAULT_MODELS.get(self.provider or "", "")
        self.max_retries = max_retries
        self._client = None
        if os.getenv("REAX_DISABLE_LLM") == "1":      # 테스트·오프라인용 스위치: 키가 있어도 호출하지 않는다
            self.provider = None
        elif self.provider == "openai" and os.getenv("OPENAI_API_KEY"):
            try:
                import openai
                self._client = openai.OpenAI(max_retries=max_retries)
            except ImportError:
                log.warning("openai 패키지가 없어 LLM을 사용하지 않습니다")
        elif self.provider == "anthropic" and os.getenv("ANTHROPIC_API_KEY"):
            try:
                import anthropic
                self._client = anthropic.Anthropic(max_retries=max_retries)
            except ImportError:
                log.warning("anthropic 패키지가 없어 LLM을 사용하지 않습니다")

    @property
    def available(self) -> bool:
        return self._client is not None

    def call_tool(self, system: str, user: str, tool: dict[str, Any], max_tokens: int = 800) -> Optional[dict]:
        """도구 호출을 강제해 JSON 결과를 받는다. 실패하면 None (개인정보는 로그에 남기지 않음, NFR-010)."""
        if not self._client:
            return None
        for deterministic in (True, False):      # 온도 0 으로 같은 입력 → 같은 판단. 모델이 거부하면 기본값으로 재시도
            try:
                if self.provider == "openai":
                    return self._call_openai(system, user, tool, max_tokens, deterministic)
                return self._call_anthropic(system, user, tool, max_tokens, deterministic)
            except Exception as e:  # noqa: BLE001 - 외부 API 오류는 모두 규칙 결과로 대체
                if deterministic and "temperature" in str(e).lower():
                    continue
                log.warning("LLM 호출 실패: %s", type(e).__name__)
                break
        return None

    def _call_anthropic(self, system: str, user: str, tool: dict[str, Any], max_tokens: int,
                        deterministic: bool = True) -> Optional[dict]:
        extra = {"temperature": 0} if deterministic else {}
        resp = self._client.messages.create(
            model=self.model, max_tokens=max_tokens, system=system, **extra,
            tools=[tool], tool_choice={"type": "tool", "name": tool["name"]},
            messages=[{"role": "user", "content": user}],
        )
        for block in resp.content:
            if block.type == "tool_use":
                return dict(block.input)
        return None

    def _call_openai(self, system: str, user: str, tool: dict[str, Any], max_tokens: int,
                     deterministic: bool = True) -> Optional[dict]:
        fn = {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool["input_schema"],
            },
        }
        resp = self._client.chat.completions.create(
            model=self.model, max_completion_tokens=max_tokens, **({"temperature": 0} if deterministic else {}),
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            tools=[fn], tool_choice={"type": "function", "function": {"name": tool["name"]}},
        )
        for call in resp.choices[0].message.tool_calls or []:
            if call.function.name == tool["name"]:
                return dict(json.loads(call.function.arguments))
        return None
