"""로그인·세션 토큰 (FR-169, NFR-007·009). 외부 라이브러리 없이 표준 라이브러리만 쓴다.

- 비밀번호: PBKDF2-HMAC-SHA256 (반복 600,000회, 사용자마다 다른 salt). 평문은 저장·로그하지 않는다.
- 세션 토큰: `base64url(payload).base64url(HMAC-SHA256)` — 서버 비밀키(REAX_AUTH_SECRET)로 서명하고 만료 시각(기본 8시간)을 담는다.
  매 요청마다 서버가 서명·만료와 계정 상태(사용 중인지, 역할이 같은지)를 확인한다.
- 비밀키가 없으면 로그인을 열지 않는다(503). 기본값으로 비밀키를 만들어 두지 않는다.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Optional

from fastapi import HTTPException

ITERATIONS = 600_000
TOKEN_TTL_SECONDS = int(os.environ.get("REAX_AUTH_TTL_SECONDS", str(8 * 3600)))
MIN_SECRET_LENGTH = 16


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str, *, iterations: int = ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), _unb64(salt), int(iters))
        return hmac.compare_digest(calc, _unb64(digest))
    except Exception:  # noqa: BLE001  (형식이 깨진 해시는 항상 불일치)
        return False


# 존재하지 않는 계정도 같은 시간이 걸리도록(계정 존재 여부 추측 방지) 쓰는 가짜 해시
DUMMY_HASH = hash_password(secrets.token_urlsafe(8), iterations=ITERATIONS)


def _secret() -> bytes:
    s = os.environ.get("REAX_AUTH_SECRET", "")
    if len(s) < MIN_SECRET_LENGTH:
        raise HTTPException(503, f"로그인 비밀키(REAX_AUTH_SECRET, {MIN_SECRET_LENGTH}자 이상)가 설정되지 않았습니다.")
    return s.encode()


def issue_token(login_id: str, role: str, *, now: Optional[float] = None) -> tuple[str, int]:
    exp = int((now or time.time()) + TOKEN_TTL_SECONDS)
    body = _b64(json.dumps({"sub": login_id, "role": role, "exp": exp}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}", exp


def decode_token(token: str, *, now: Optional[float] = None) -> Optional[dict]:
    """서명과 만료가 맞으면 payload, 아니면 None. (비밀키가 없으면 None — 토큰을 믿지 않는다)"""
    try:
        body, sig = token.split(".")
        expected = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(_unb64(body))
        if data["exp"] < (now or time.time()) or data["role"] not in ("head", "ops", "sales"):
            return None
        return data
    except Exception:  # noqa: BLE001
        return None
