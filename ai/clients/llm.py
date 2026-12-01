"""외부 LLM 연결 (NFR-002·009·026).

- API 키는 환경 변수 ANTHROPIC_API_KEY 로만 받는다 (클라이언트·저장소에 노출 금지).
- 모델은 REAX_LLM_MODEL 로 교체할 수 있다 (모델 교체 가능성).
- 키가 없거나 호출이 실패하면 None 을 돌려주고, 에이전트는 규칙 결과 + 담당자 확인으로 처리한다 (NFR-019).
"""
from __future__ import annotations

import logging
import os
from typing import Any, Optional

log = logging.getLogger(__name__)
DEFAULT_MODEL = "claude-haiku-5-5"


class LLMClient:
    def __init__(self, model: Optional[str] = None, max_retries: int = 2):
        self.model = model or os.getenv("REAX_LLM_MODEL", DEFAULT_MODEL)
        self.max_retries = max_retries
        self._client = None
        if os.getenv("ANTHROPIC_API_KEY"):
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
        try:
            resp = self._client.messages.create(
                model=self.model, max_tokens=max_tokens, system=system,
                tools=[tool], tool_choice={"type": "tool", "name": tool["name"]},
                messages=[{"role": "user", "content": user}],
            )
            for block in resp.content:
                if block.type == "tool_use":
                    return dict(block.input)
        except Exception as e:  # noqa: BLE001 - 외부 API 오류는 모두 규칙 결과로 대체
            log.warning("LLM 호출 실패: %s", type(e).__name__)
        return None
