"""테스트 공통 설정: 개발용 헤더 방식(X-Role)을 켜고 로그인 비밀키를 둔다. 로그인 동작 테스트(test_auth)는 헤더 방식을 끄고 검사한다."""
import os

os.environ.setdefault("REAX_ALLOW_ROLE_HEADER", "1")
os.environ.setdefault("REAX_LLM_REPLAY", "0")       # 저장된 AI 답 파일을 테스트 DB 에 넣지 않는다
os.environ.setdefault("REAX_DISABLE_LLM", "1")        # 테스트는 .env 에 키가 있어도 실제 AI 를 부르지 않는다
os.environ.setdefault("REAX_STARTUP_ANALYZE", "0")    # 테스트는 필요한 분석을 직접 실행한다
os.environ.setdefault("REAX_DEV_BOOTSTRAP", "0")      # 테스트는 계정을 직접 만든다 (자동 데모 계정 끔)
os.environ.setdefault("REAX_AUTH_SECRET", "test-secret-for-pytest-only-0123456789")
os.environ.setdefault("REAX_AS_OF", "2026-10-01")       # 기준일 기본값이 실제 오늘로 바뀌어도 테스트는 예전 기준일(10.01)로 고정
