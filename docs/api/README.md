# ReAx API 명세서

현재 구현된 행사·참가자·설문·현장 메모·동일인 병합 API 15개를 정리했습니다. 기준 주소는 `http://127.0.0.1:8000`입니다. 서버를 실행하면 [Swagger UI](http://127.0.0.1:8000/docs)에서 요청을 보내고 [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)에서 필드별 스키마를 확인할 수 있습니다.

## 시작하기

Python 개발 환경을 활성화하고, 로컬 PostgreSQL의 접속 URL을 `DATABASE_URL`에 설정합니다. 저장소 루트에서 실행합니다. 데모 데이터 적재는 새 DB를 준비할 때 실행합니다.

```bash
python -m pip install -r backend/requirements.txt
python scripts/seed_demo_data.py
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## API 한눈에 보기

| 메서드·경로 | 요청 입력 | 성공 응답 | 현재 인증 |
|---|---|---|---|
| `GET /api/events` | 없음 | `200` 행사 상세 배열(최근 행사일 순) | 없음 |
| `GET /api/events/{event_id}` | 행사 ID | `200` 행사 상세 | 없음 |
| `GET /api/events/{event_id}/attendees` | 행사 ID | `200` 참석자 배열 | 없음 |
| `GET /api/participants` | 없음 | `200` 참가자 배열(이메일 순): 프로필, 참여 이력, 현재 동의와 충돌 여부, 최근 과거 연락 | 없음 |
| `GET /api/field-notes/recent` | 선택 쿼리 `limit`(1~50, 기본 5) | `200` 최근 현장 메모 배열(최신순) | 없음 |
| `GET /api/surveys/unlinked` | 없음 | `200` 참가자에 연결되지 않은 설문 중 연락처 확인 대상을 뺀 배열 | 없음 |
| `GET /api/participants/{participant_id}` | 참가자 UUID | `200` 참가자 상세 | 없음 |
| `POST /api/events/{event_id}/roster` | 행사 ID, `file` 엑셀 | `200` 처리 건수와 행사 집계 | 없음 |
| `POST /api/surveys/import` | `file` 엑셀 | `200` 신규·중복·확인 필요 건수 | 없음 |
| `POST /api/events/{event_id}/roster/validate` | 행사 ID, `file` 엑셀 | `200` 저장 없는 검증 결과 | 없음 |
| `POST /api/surveys/validate` | `file` 엑셀 | `200` 저장 없는 검증 결과 | 없음 |
| `GET /api/surveys/contact-check` | 선택 쿼리 `event_id` | `200` 연락처 확인 목록 | 없음 |
| `POST /api/events/{event_id}/participants/{participant_id}/notes` | 행사 ID, 참가자 UUID, JSON | `201` 생성된 메모 | 로컬 작성자 토큰 |
| `GET /api/participants/merge-candidates` | 없음 | `200` 동일인 후보 쌍 배열 | 로컬 운영 매니저 토큰 |
| `POST /api/participants/merge` | 참가자 UUID 두 개와 선택 확인값을 담은 JSON | `200` 대표·이전 참가자 ID | 로컬 운영 매니저 토큰 |

현재 인증 열은 **로컬 개발 구현**을 설명합니다. 팀 공용 로그인, 영업팀의 인계 건 접근 제한, 운영 매니저의 발송 승인 권한은 [데이터 계약의 역할별 기준](../requirements/event_participant_data_contract.md#역할별-데이터-접근과-승인)을 따를 예정입니다.

## 1. 행사와 참가자 조회

**행사 상세**는 `GET /api/events/E01`처럼 호출합니다. 등록된 행사의 정보와 실제 DB 명단 기준 집계를 반환합니다. 예시에서 종료 시각과 링크는 아직 입력되지 않은 값입니다.

```json
{
  "event_id": "E01",
  "name": "CEO 인사이트 특강 (서울)",
  "event_type": "대표 특강",
  "event_date": "2026-07-09",
  "ended_at": null,
  "materials_url": null,
  "survey_url": null,
  "reported_application_count": 96,
  "reported_attendance_count": 80,
  "applications": 96,
  "attended": 80,
  "absent": 16,
  "unknown": 0
}
```

`reported_application_count`와 `reported_attendance_count`는 원본 행사 목록의 수치입니다. `applications`, `attended`, `absent`, `unknown`은 현재 저장된 참여 기록을 집계하므로 출석 정정 후에는 원본 수치와 다를 수 있습니다.

**참석자 목록**은 실제 참석자만 반환하며 각 항목은 `participant_id`, `name`, `email`로 구성됩니다. 참가자 상세로 이동할 때는 이 목록의 `participant_id`를 사용합니다. 등록된 행사에 참석자가 없으면 `[]`를 반환합니다.

**참가자 상세**는 UUID로 조회합니다. 병합 전 UUID를 넣으면 응답의 `participant_id`에 대표 프로필의 UUID가 반환됩니다.

| 응답 필드 | 사용 방법 |
|---|---|
| `participant_id`, `name`, `email` | 참가자 식별과 표시 |
| `company_name_raw`, `company_name_normalized`, `job_title`, `company_size`, `acquisition_source`, `updated_at` | 회사 정보, 직책, 회사 규모, 유입 경로, 프로필 수정 시각 |
| `current_consent`, `consent_event_id`, `consent_conflict` | 현재 마케팅 동의 상태, 근거 행사, 행사 간 동의 값 차이 여부 |
| `merged_profile_count` | 이 프로필로 병합된 이전 프로필 수 |
| `participations[]` | 참여 ID, 행사 정보, 출석 상태, 사전 질문, 행사별 수신 동의와 원본 값 |
| `survey_responses[]` | 응답 ID, 행사, 응답 시각과 Q5~Q7. `desired_topic`은 Q5, `adoption_intent`는 Q6, `contact_requested`는 Q7입니다. |
| `historical_contacts[]`, `field_notes[]` | 과거 연락 기록과 현장 메모 |

날짜는 `YYYY-MM-DD`, 시각은 오프셋을 포함한 ISO 8601 형식입니다. 값이 없는 선택 필드는 `null`, 연결 기록이 없는 목록은 `[]`입니다.

| 상태 필드 | 응답 값 |
|---|---|
| `attendance_status` | `attended` 참석, `absent` 불참, `unknown` 미확정 |
| `current_consent`, `consent_status` | `opted_in` 동의, `opted_out` 미동의, `unknown` 미확인, `null` 연결된 값 없음 |
| `adoption_intent` | `yes` 예, `considering` 검토 중, `no` 아니오, `null` 미응답 |
| `contact_requested` | `true` 연락 희망, `false` 연락 미희망, `null` 미응답 |

## 2. 행사 명단 업로드

등록된 행사에 지원하는 세 가지 양식 중 하나의 `.xlsx`를 `multipart/form-data`의 `file` 필드로 보냅니다.

```bash
curl -F 'file=@data/raw/가상데이터/01_참가자명단_E01_CEO인사이트특강_서울.xlsx' \
  http://127.0.0.1:8000/api/events/E01/roster
```

응답의 `processed`는 파일의 처리 대상 행 수, `inserted`는 새 행사 참여 건수, `updated`는 기존 참여·동의·프로필에 변경이 적용된 행 수, `unchanged`는 변경 없이 처리한 행 수입니다. `event`에는 업로드 직후의 행사 상세와 집계가 들어 있습니다.

같은 명단은 중복 생성되지 않습니다. 출석을 정정해도 기존 참여 ID가 유지되며, 파일에 빠진 기존 등록 행은 그대로 남습니다. 과거 명단을 올릴 때도 더 최근 행사의 공통 프로필이 유지됩니다.

## 3. 설문 등록과 연락처 확인

`POST /api/surveys/import`는 `응답` 시트에 행사 ID·응답일·Q1~Q8 열이 있는 `.xlsx`를 받습니다. 여러 행사 응답을 같은 파일로 보낼 수 있습니다. 대상 행사와 명단을 먼저 등록합니다.

```bash
curl -F 'file=@data/raw/가상데이터/02_만족도설문_문항과응답.xlsx' \
  http://127.0.0.1:8000/api/surveys/import

curl 'http://127.0.0.1:8000/api/surveys/contact-check?event_id=E01'
```

설문 등록 응답은 `inserted` 신규 응답, `duplicates` 기존 응답, `contact_check` 이번에 새로 등록된 응답 중 연락처 확인 필요 건수입니다. 설문이 비어 있는 데모 DB에서 최초 업로드 결과는 `{"inserted":45,"duplicates":0,"contact_check":8}`입니다. 초기화 스크립트로 설문을 이미 적재했다면 동일 파일의 45건은 중복으로 집계됩니다.

연락처 확인 목록은 Q7에서 연락을 희망하고 Q8 이메일이 비어 참가자와 연결되지 않은 응답을 반환합니다. `event_id`를 생략하면 전체 목록을 반환합니다. 항목에는 `response_id`, `event_id`, `responded_at`, `desired_topic`, `adoption_intent`, `source_type`(`file` 또는 `simulated_sheet`), `link_issue: "missing_email"`, `status: "연락처 확인 필요"`가 있습니다. 해당하는 응답이 없으면 `[]`입니다.

### 저장 전 검증과 통과 행 등록

`POST /api/events/{event_id}/roster/validate`와 `POST /api/surveys/validate`는 같은 `file`을 받아 **저장하지 않고** 결과를 반환합니다.

| 필드 | 의미 |
|---|---|
| `total` | `succeeded` + `failed` + `duplicates` + `needs_review` |
| `succeeded` | 등록하면 새로 저장되거나 갱신되는 행 |
| `failed` | 형식 오류 행 |
| `duplicates` | 이미 저장돼 변경이 없는 행과 파일 안에서 반복된 행(처음 행만 사용) |
| `needs_review` | 참석·동의·Q6·Q7에 알 수 없는 값이 있는 행 |
| `template`, `matched_columns` | 인식한 명단 양식(A~C, 설문은 `null`)과 찾은 항목 수 |
| `standardizations[]` | 항목별 원본 값, 표준 값, 규칙 |
| `issues[]` | 제외되는 행의 번호, 구분(`invalid`, `unknown_value`, `duplicate`), 항목, 값, 사유 |
| `contact_checks[]` | 연락을 원하지만 이메일이 없는 설문 응답의 행 번호와 행사 ID. 저장 대상이며 이미 저장된 응답도 포함합니다. 명단 검증은 `[]` |

등록 API(`/roster`, `/surveys/import`)에 `?skip_invalid=true`를 붙이면 `issues`의 행을 빼고 나머지만 저장합니다. 붙이지 않으면 기존처럼 오류가 하나라도 있을 때 전체를 롤백합니다. 필수 열이 없거나 파일을 읽을 수 없으면 두 경우 모두 `422`입니다.

## 4. 현장 메모 작성

`POST /api/events/{event_id}/participants/{participant_id}/notes`에 JSON을 보냅니다. 해당 행사에 등록된 참가자의 UUID가 필요합니다.

```json
{
  "message": "행사 현장에서 교육 과정 문의를 받았습니다.",
  "commitment": "과정 소개 자료를 전달합니다."
}
```

`message`는 필수이며 공백만 입력하면 거부됩니다. `commitment`는 생략할 수 있습니다. 서버는 `REAX_LOCAL_NOTE_TOKEN`과 일치하는 Bearer 토큰을 확인해 `REAX_LOCAL_NOTE_AUTHOR_ID`를 작성자로 기록합니다. 생성 응답에는 `note_id`, `event_id`, `participant_id`, `author_id`, `recorded_at`, `message`, `commitment`가 포함됩니다. 작성한 메모는 참가자 상세의 `field_notes`에서 확인합니다. [토큰 설정과 요청 예시](field_note_api.md)

## 5. 동일인 후보 확인과 병합

두 API 모두 서버의 `REAX_LOCAL_MERGE_MANAGER_TOKEN`과 일치하는 토큰을 `Authorization: Bearer <token>`으로 받습니다.

**후보 조회**는 이름과 정규화 회사명이 같고 이메일이 다른 프로필의 쌍을 반환합니다. 항목은 `status: "확인 필요"`와 두 프로필의 `participants` 배열로 구성됩니다. 각 프로필에는 `participant_id`, `name`, `email`, `company_name_normalized`가 포함됩니다. 현재 원본 명단에서 후보는 0건입니다.

**병합 확정**은 `POST /api/participants/merge`에 두 프로필의 UUID를 보냅니다. `first_id`와 `second_id`는 필수이며, 최근에 수정된 프로필이 대표가 됩니다. `keep_representative_event_records`는 선택이며 기본값은 `false`입니다.

```json
{
  "first_id": "11111111-1111-4111-8111-111111111111",
  "second_id": "22222222-2222-4222-8222-222222222222",
  "keep_representative_event_records": false
}
```

같은 행사 기록이 겹치면 `409`의 `detail.event_id`와 `detail.representative_participant_id`를 확인합니다. 대표의 해당 행사 기록을 유지하기로 결정한 경우 `keep_representative_event_records: true`로 다시 요청합니다. 성공 응답은 대표 `participant_id`와 `previous_participant_id`를 반환합니다. 설문·과거 연락·현장 메모는 대표 프로필에 연결됩니다. [토큰 설정과 병합 예시](participant_merge_api.md)

## 오류 응답

| 상태 | 발생 조건 |
|---|---|
| `401` | 메모 작성 또는 동일인 후보·병합 호출에 필요한 토큰이 없거나 일치하지 않음 |
| `404` | 행사나 참가자를 찾을 수 없거나 메모 대상 참가자가 해당 행사에 등록되지 않음 |
| `409` | 같은 행사 기록을 유지할지 확인이 필요한 병합 요청 |
| `415` | 명단·설문 업로드 파일 확장자가 `.xlsx`가 아님 |
| `422` | 요청 필드·UUID·업로드 데이터가 유효하지 않거나 병합 후보 조건을 충족하지 않음 |
| `503` | 메모 작성 또는 동일인 후보·병합에 필요한 서버 측 토큰 설정이 없음 |

명단·설문 파일의 검증 오류는 `detail.message`와 확인 가능한 경우 엑셀 행 번호인 `detail.row`를 반환합니다. 행을 특정할 수 없으면 `row`는 `null`입니다. 잘못된 파일은 해당 요청 전체를 롤백합니다. FastAPI 요청 형식 검증 오류의 `detail`은 오류 배열이며, 리소스를 찾을 수 없는 경우처럼 업무 오류에서는 문자열일 수 있습니다.
