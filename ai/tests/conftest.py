"""테스트는 .env 에 키가 있어도 실제 AI 를 부르지 않는다 (가짜 클라이언트로 검사)."""
import os

os.environ.setdefault("REAX_LLM_REPLAY", "0")       # 저장된 AI 답 파일을 테스트 DB 에 넣지 않는다
os.environ.setdefault("REAX_DISABLE_LLM", "1")
