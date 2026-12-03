"""테스트는 .env 에 키가 있어도 실제 AI 를 부르지 않는다 (가짜 클라이언트로 검사)."""
import os

os.environ.setdefault("REAX_DISABLE_LLM", "1")
