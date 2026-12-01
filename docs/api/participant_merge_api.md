# 동일인 후보 확인과 병합 API

[서버 실행 안내](event_participant_read_api.md)에 따라 로컬 API를 실행합니다. 팀 공용 로그인 연동 전에는 운영 매니저 전용 Bearer 토큰을 사용합니다. 서버 실행 전 셸에서 토큰을 생성하고 요청의 `Authorization` 헤더에 같은 값을 전달합니다.

```bash
export REAX_LOCAL_MERGE_MANAGER_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"

curl -H "Authorization: Bearer ${REAX_LOCAL_MERGE_MANAGER_TOKEN}" \
  http://127.0.0.1:8000/api/participants/merge-candidates
```

`GET /api/participants/merge-candidates`는 이름과 정규화 회사명이 같고 이메일이 다른 참가자 쌍을 반환합니다. 각 항목의 `status`는 `확인 필요`이며, `participants` 배열에 두 사람의 참가자 ID, 이름, 이메일, 정규화 회사명이 들어 있습니다. 검토할 후보가 없으면 빈 배열을 반환합니다.

확인한 후보의 ID 두 개를 다음 요청에 넣습니다.

```bash
curl -X POST 'http://127.0.0.1:8000/api/participants/merge' \
  -H "Authorization: Bearer ${REAX_LOCAL_MERGE_MANAGER_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{"first_id":"<첫_참가자_UUID>","second_id":"<둘째_참가자_UUID>"}'
```

병합 시 최근 수정된 프로필을 대표로 선택합니다. 성공 응답의 `participant_id`는 대표 ID이고 `previous_participant_id`는 이전 ID입니다. 이전 ID로 조회해도 대표 프로필이 반환되며, 설문·과거 연락·현장 메모는 대표 프로필에서 조회됩니다.

두 프로필에 같은 행사 기록이 있으면 `409`를 반환하며 `detail.event_id`와 `detail.representative_participant_id`를 반환합니다. 두 프로필의 행사별 참석·질문·동의 기록을 확인한 뒤 대표 프로필의 행사 기록을 유지하는 데 동의하면 `"keep_representative_event_records": true`로 다시 요청합니다. 이전 참가자의 해당 행사 참여·동의 기록은 대표 기록으로 통합되며, 연결된 설문은 대표 프로필에 남습니다.

| 상태 | 조건 |
|---|---|
| `401` | 운영 매니저 Bearer 토큰이 없거나 일치하지 않음 |
| `404` | 요청한 참가자 프로필 중 하나를 찾을 수 없음 |
| `409` | 중복 행사 기록 처리에 대한 확인이 필요함 |
| `422` | ID 형식이 잘못됐거나 두 ID가 같거나, 두 프로필이 동일인 후보 조건을 충족하지 않음 |
| `503` | 서버에 운영 매니저 토큰이 설정되지 않음 |
