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
| `GET /api/events/E01` | 행사 기본 정보, 종료 시각, 자료·설문 링크, 명단에서 집계한 신청·참석·불참·미확정 건수 |
| `GET /api/events/E01/attendees` | 실제 참석자의 UUID, 이름, 이메일 목록. 참가자 상세 조회에는 목록의 `participant_id`를 사용합니다. |
| `GET /api/participants/{participant_id}` | 프로필, 행사 이력과 사전 질문, 현재 수신 동의, 연결된 설문 Q5~Q7, 과거 연락, 현장 메모 |

E01의 행사 상세 예시는 `applications: 96`, `attended: 80`, `absent: 16`, `unknown: 0`입니다. 입력되지 않은 종료 시각과 링크는 `null`입니다. 등록된 행사에 참석자가 없으면 참석자 목록으로 빈 배열을 반환합니다. 존재하지 않는 행사나 참가자는 `404`, UUID 형식이 잘못된 참가자 ID는 `422`를 반환합니다.

참가자 상세의 `participations[].pre_event_question`과 `survey_responses[].desired_topic`은 맞춤 연락 작성에 사용합니다. `survey_responses[].adoption_intent`는 `yes`, `considering`, `no`, `null` 중 하나이며, `contact_requested`는 `true`, `false`, `null` 중 하나입니다. `current_consent`는 `opted_in`, `opted_out`, `unknown`, `null` 중 하나입니다. `consent_event_id`로 현재 동의의 근거 행사를 알 수 있습니다. 병합 전 참가자 ID를 사용하면 대표 프로필을 반환합니다.
