import os
from secrets import compare_digest
from typing import Annotated

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

local_author_token = HTTPBearer(
    auto_error=False,
    scheme_name="LocalFieldNoteToken",
)


def get_field_note_author(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Security(local_author_token)
    ],
) -> str:
    # 로그인한 사용자(세션 토큰)는 본인 아이디로 메모를 남긴다. 로컬 토큰은 기존 방식 그대로 유지.
    if credentials is not None and os.environ.get("REAX_AUTH_SECRET"):
        from app.security import auth

        data = auth.decode_token(credentials.credentials)
        if data:
            return data["sub"]
    author_id = os.environ.get("REAX_LOCAL_NOTE_AUTHOR_ID", "").strip()
    token = os.environ.get("REAX_LOCAL_NOTE_TOKEN", "")
    if not author_id or not token:
        raise HTTPException(
            status_code=503, detail="현장 메모 작성자 인증이 설정되지 않았습니다."
        )
    if credentials is None or not compare_digest(
        credentials.credentials.encode(), token.encode()
    ):
        raise HTTPException(
            status_code=401,
            detail="현장 메모 작성에 유효한 인증 토큰이 필요합니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return author_id
