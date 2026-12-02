import os
from secrets import compare_digest
from typing import Annotated

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

manager_token = HTTPBearer(auto_error=False, scheme_name="LocalMergeManagerToken")


def require_merge_manager(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Security(manager_token)
    ],
) -> None:
    # 로그인한 운영 매니저(세션 토큰)는 그대로 인정한다. 로컬 토큰은 기존 방식 그대로 유지.
    if credentials is not None:
        from app.security import auth

        data = auth.decode_token(credentials.credentials) if os.environ.get("REAX_AUTH_SECRET") else None
        if data and data["role"] == "ops":
            return
        if data:
            raise HTTPException(status_code=403, detail="동일인 병합은 행사 운영 매니저만 할 수 있습니다.")
    expected = os.environ.get("REAX_LOCAL_MERGE_MANAGER_TOKEN", "")
    if not expected:
        # 예전 방식의 로컬 토큰이 서버에 없는 것은 정상이다. 행사 운영 매니저로 로그인하면 된다.
        raise HTTPException(
            status_code=401,
            detail="동일인 병합은 행사 운영 매니저로 로그인해야 합니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if credentials is None or not compare_digest(
        credentials.credentials.encode(), expected.encode()
    ):
        raise HTTPException(
            status_code=401,
            detail="유효한 운영 매니저 토큰이 필요합니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
