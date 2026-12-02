# 행사·참가자 조회 API

로컬 개발 DB에 데모 데이터가 적재돼 있어야 합니다. 저장소 루트에서 의존성을 설치하고, 자기 PostgreSQL에 맞는 `DATABASE_URL`을 설정한 뒤 서버를 실행합니다.

```bash
python -m pip install -r backend/requirements.txt
python scripts/seed_demo_data.py
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

데모 DB 초기화는 처음 준비할 때 실행합니다. 대화형 API 문서는 `http://127.0.0.1:8000/docs`에서 볼 수 있고, OpenAPI 명세는 `/openapi.json`으로 조회합니다. 현재 구현은 로그인과 역할 검사를 붙이기 전의 로컬 개발용 API입니다.

| 요청 | 반환 내용 |
|---|---|
| `GET /api/events` | 모든 행사의 배열. 최근 행사일 순이며 각 항목은 행사 상세와 같은 필드. 행사가 없으면 `[]` |
| `GET /api/events/E01` | 행사 기본 정보, 종료 시각, 자료·설문 링크, 명단에서 집계한 신청·참석·불참·미확정 건수 |
| `GET /api/events/E01/attendees` | 실제 참석자의 UUID, 이름, 이메일 목록. 참가자 상세 조회에는 목록의 `participant_id`를 사용합니다. |
| `GET /api/participants/{participant_id}` | 프로필, 행사 이력과 사전 질문, 현재 수신 동의, 연결된 설문 Q5~Q7, 과거 연락, 현장 메모 |

E01의 행사 상세 예시는 `applications: 96`, `attended: 80`, `absent: 16`, `unknown: 0`입니다. 입력되지 않은 종료 시각과 링크는 `null`입니다. 등록된 행사에 참석자가 없으면 참석자 목록으로 빈 배열을 반환합니다. 존재하지 않는 행사나 참가자는 `404`, UUID 형식이 잘못된 참가자 ID는 `422`를 반환합니다.

참가자 상세의 `participations[].pre_event_question`과 `survey_responses[].desired_topic`은 맞춤 연락 작성에 사용합니다. `survey_responses[].adoption_intent`는 `yes`, `considering`, `no`, `null` 중 하나이며, `contact_requested`는 `true`, `false`, `null` 중 하나입니다. `current_consent`는 `opted_in`, `opted_out`, `unknown`, `null` 중 하나입니다. `consent_event_id`로 현재 동의의 근거 행사를 알 수 있습니다. 병합 전 참가자 ID를 사용하면 대표 프로필을 반환합니다.

`interest_profile`은 B(ai-engine)가 저장한 누적 관심사 프로필입니다. 관심사 항목(`interests[].interest_id·topic·role`)과 판단 근거(`evidence[]`의 기록 ID·원문 인용·행사, 질문·설문 수, 반복 여부, 날짜 간격), 참석 수, 도입 의향(Q6)·연락 희망(Q7)이 들어 있습니다. `POST /api/interest-profiles/run`으로 분석하기 전에는 `null`입니다. 자세한 구조는 `docs/api/b-part-api.md`를 보세요.

## 행사 명단 등록

`POST /api/events/{event_id}/roster`는 등록된 행사에 참가자 명단을 추가하거나 기존 참가 기록을 갱신합니다. 지원되는 세 가지 엑셀 양식 중 하나를 `multipart/form-data`의 `file` 필드로 보냅니다.

```bash
curl -F 'file=@data/raw/가상데이터/01_참가자명단_E01_CEO인사이트특강_서울.xlsx' \
  http://127.0.0.1:8000/api/events/E01/roster
```

성공하면 `200`과 함께 `processed`, `inserted`, `updated`, `unchanged` 건수 및 최신 행사 집계인 `event`를 반환합니다. 같은 명단을 그대로 올리면 기존 데이터는 `unchanged`로 집계됩니다. 출석을 정정하면 기존 참가 이력 ID가 유지됩니다. 파일에 없는 기존 참가자는 행사 명단에 그대로 남습니다. 더 최근 행사에 이미 등록된 참가자의 공통 프로필은 최신 행사 기준으로 유지합니다.

등록되지 않은 행사는 `404`, `.xlsx` 이외의 파일은 `415`, 읽을 수 없거나 유효하지 않은 명단은 `422`를 반환합니다. 명단 검증 오류는 `detail.message`와 확인 가능한 경우 엑셀 행 번호인 `detail.row`를 포함합니다. 파일 내 오류가 발생하면 그 요청에서 변경한 전체 데이터가 롤백됩니다. 운영 매니저 권한 검사를 연결하기 전에는 로컬 개발 환경에서 사용합니다.
