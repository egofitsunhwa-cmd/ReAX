# 현장 메모 작성 API

`POST /api/events/{event_id}/participants/{participant_id}/notes`는 해당 행사에 등록된 참가자에게 현장 메모를 추가합니다. 등록 성공 시 `201`과 함께 메모 ID, 행사 ID, 참가자 ID, 작성자 ID, 작성 시각, 본문과 약속 사항을 반환합니다. 작성 시각은 DB에서 기록합니다.

## 로컬 실행

팀 공용 로그인 연동 전에는 서버가 로컬 토큰을 작성자 ID 한 개에 매핑합니다. 서버를 실행할 셸에서 자신의 개발용 작성자 ID와 토큰을 설정합니다. 서버 실행은 [행사·참가자 조회 API 안내](event_participant_read_api.md)를 따릅니다.

```bash
export REAX_LOCAL_NOTE_AUTHOR_ID='local-manager'
export REAX_LOCAL_NOTE_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
```

같은 토큰을 요청 헤더에 넣습니다. 참가자 ID는 행사 참석자 목록이나 참가자 상세 응답에서 확인할 수 있습니다.

```bash
curl -X POST 'http://127.0.0.1:8000/api/events/E01/participants/<참가자_UUID>/notes' \
  -H "Authorization: Bearer ${REAX_LOCAL_NOTE_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{"message":"행사 현장에서 교육 과정 문의를 받았습니다.","commitment":"과정 소개 자료를 전달합니다."}'
```

`message`는 필수이고 `commitment`는 선택입니다. 작성자는 서버에서 인증 정보로 확인합니다. 작성 후 `GET /api/participants/{participant_id}`의 `field_notes`에서 조회할 수 있습니다.

## 최근 메모 조회

`GET /api/field-notes/recent?limit=5`는 참가자 구분 없이 가장 최근에 쓴 메모를 최신순으로 반환합니다. `limit`은 1~50이며 기본값은 5입니다. 항목은 `note_id`, `event_id`, `participant_id`, `participant_name`, `author_id`, `recorded_at`, `message`로 구성됩니다. 현재는 인증 없이 조회하는 로컬 개발용입니다.

| 상태 | 조건 |
|---|---|
| `401` | Bearer 토큰이 없거나 일치하지 않음 |
| `404` | 행사에 해당 참가자의 등록 이력이 없음 |
| `422` | UUID 형식이 잘못됐거나 메모 본문이 비었거나 정의되지 않은 필드가 포함됨 |
| `503` | 서버에 로컬 작성자 ID 또는 토큰을 설정하지 않음 |
