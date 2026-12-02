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
    expected = os.environ.get("REAX_LOCAL_MERGE_MANAGER_TOKEN", "")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="동일인 병합을 위한 운영 매니저 인증이 설정되지 않았습니다.",
        )
    if credentials is None or not compare_digest(
        credentials.credentials.encode(), expected.encode()
    ):
        raise HTTPException(
            status_code=401,
            detail="유효한 운영 매니저 토큰이 필요합니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
