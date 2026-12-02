# C 파트 — 수신 동의 발송 판단 · 연락 기준 (한지원)

기준: 노션 요구사항 정리(담당자 한지원) · 메일 정책 v1.0 2장·3장·5장 · 권한정책 v0.9 · 2026-12-02 결정.
판단 코드는 `backend/app/modules/consent/`, 화면은 `frontend/src/app/contact-criteria/` (O-11).
김선화(B) 파일은 고치지 않는다. 내 판단은 서버를 켤 때 `install()` 이 같은 이름의 함수 자리에 **갈아 끼운다** (아래 "갈아 끼우기").

## 판단표 (FR-099~104·107·199)

| 메일 | 받는 사람 | 비고 |
|---|---|---|
| 감사 `thank_you` | 참석자 전원 (동의 무관) | 미동의자도 받음 (FR-100) |
| 맞춤 연락 `custom` | 참석 + 수신 동의 | 질문이 없어도 보냄 |
| 답변 `answer` | 참석 + 수신 미동의 + 질문 있음 | 서비스 소개 없이 질문의 답 + 직접 관련 글 최대 1편 (FR-199) |
| 2주 글 `regular` · 뉴스레터 `newsletter` | 수신 동의자 (불참 동의자 포함) | 고객사 확인 필요 (FR-104) |
| 회신 답장 `reply` | 받은 메일에 답하는 경우 | 예외 — 연락처만 확인 |

- 동의 미확인은 미동의로 보고 "확인 필요"(FR-107). 이메일이 없거나 형식이 틀리면 어떤 메일도 보내지 않는다.
- 같은 사람의 동의 값이 행사마다 다르면 **가장 최근 행사의 값**이 모든 행사에 적용된다 (FR-107). 같은 날이면 거부.
- 사유 이름 9개 (FR-106, `consent/reasons.py`): 불참 · 수신 미동의 · 동의 미확인 · 연락처 확인 필요 · 영업팀에 넘어감 · 이미 보냄 · 관련 글 없음 · 기한 지남 · 현장에서 이미 답함. 메일 종류별로 쓰는 사유가 정해져 있다.
- **영업팀에 넘어간 고객(사람 × 그 행사)의 맞춤·답변 메일은 제외가 아니라 '보류'** — 초안은 평소처럼 만들고, 승인 단계에서 잡히며 본부장이 한 통씩 풀어 보낸다. 감사·2주 글·뉴스레터는 계속 보낸다.

## API — 연락 기준 `/api/contact-criteria` (FR-105)

| 메서드 · 경로 | 권한 | 설명 |
|---|---|---|
| `GET /api/contact-criteria` | 본부장·매니저 | 한 화면 데이터: 그룹별 항목(값·처음 값·바뀜·고정 여부·`applied`)·`can_edit`·`can_request`·대기 요청 수. 영업팀 403 |
| `GET /api/contact-criteria/rules` | 본부장·매니저 | 메일 종류별 허용 규칙, 쓰는 제외 사유(`reasons`), 보류로 다루는 사유(`holds`) |
| `PUT /api/contact-criteria/{key}` `{value, reason}` | 본부장 | 값 바꾸기. 이유 필수, 형식·범위 검사 422, 고정 항목 422. 이전 값·새 값·누가·언제 이력 저장 |
| `POST /api/contact-criteria/{key}/reset` `{reason}` | 본부장 | 항목을 처음 값으로. 이유 필수 |
| `POST /api/contact-criteria/{key}/change-requests` `{value, reason}` | 운영 매니저 | 변경 요청 (본부장 화면에 대기 건수) |
| `GET /api/contact-criteria/change-requests?status=` | 본부장·매니저 | 요청 목록 |
| `POST /api/contact-criteria/change-requests/{id}/apply` · `/reject` `{note}` | 본부장 | 요청 적용·반려 |
| `GET /api/contact-criteria/history?key=` | 본부장·매니저 | 변경 이력 |

상단바 알림(FR-105): 본부장 화면의 `알림` 버튼이 `GET /api/contact-criteria/change-requests?status=pending` 의 `pending_count` 를 보여 주고 연락 기준 화면으로 보낸다. 요청이 없으면 숫자를 숨기고, 본부장이 아닌 역할은 시안의 고정 모양 그대로다.

항목: 수신 동의 규칙 8개(바꿀 수 있는 것은 `decliner_answer` 하나, 나머지는 정책 고정), 임원 직함 `exec_titles`, 바로 인계 기한 `handoff_due_days` (행사일 + 영업일, 처음 값 2, 1~5).
다른 사람 요구사항 값(발송 시각·맞춤 연락 기한·업무 시간 등)은 여기서 다루지 않는다. 값은 바꾼 뒤 새로 만드는 초안부터 적용된다.
읽는 입구: `consent.criteria.get_value(db, "exec_titles")` (DB 세션을 받는다). `applied: true` 는 영업 인계 규칙(sales-lead)이 읽는 `exec_titles`·`handoff_due_days`.

## API — 재검사 · 제외 목록 · 답변 담당 `/api/consent` (FR-106·199)

| 메서드 · 경로 | 권한 | 설명 |
|---|---|---|
| `POST /api/consent/recheck?event_id=` · `?participant_id=` | 본부장·매니저 | 이메일·동의·참석을 고쳤거나 명단·설문을 다시 올린 뒤 재검사 (FR-106 ③). 사유가 풀린 사람의 초안만 새로 생기고(`new_drafts`) 이미 나간 메일·담당자가 고친 초안은 그대로. 맞춤·답변은 행사 후 7일이 지났으면 `기한 지남`으로 남김. 명단·설문 업로드 뒤에는 자동 실행(`REAX_AUTO_RECHECK=0` 으로 끔). 없는 행사·참가자 404 |
| `GET /api/consent/exclusions?kind=&event_id=` · `kind=regular\|newsletter&issue_date=` | 본부장·매니저 | 그 행사(회차)에서 이 종류의 메일을 받지 않는 사람과 사유 (`total`·`by_reason`·`people`), 영업팀에 넘어가 **보류**된 사람 (`held_total`·`held`, `hold: "보류 · 영업팀에 넘어감"`). `rerouted_to`: 미동의 질문자처럼 다른 메일(answer)로 가는 경우. 영업팀 403, 없는 행사 404, 잘못된 입력 422 |
| `GET /api/consent/answer-needed?event_id=&mine=` | 세 역할 | '답변 필요'인 답변 메일과 담당 (FR-199). 지정이 없으면 운영 매니저가 먼저 쓴다. 영업팀장은 자기에게 지정된 것만, 질문만 보이고 누구인지는 가림 |
| `PUT /api/consent/answer-assignments` `{draft_id, assignee_role, assignee_name?, note?}` | 본부장 | 매니저가 못 쓰는 답의 담당을 운영 매니저(`ops`)·영업팀장(`sales`) 중에서 지정. 다시 지정하면 바뀜. '답변 필요'가 아니면 409, 잘못된 역할 422 |
| `DELETE /api/consent/answer-assignments/{draft_id}` | 본부장 | 지정 풀기 (다시 운영 매니저가 담당) |

화면은 `/answer-assignments`(답변 담당): 본부장은 담당 지정·변경·풀기, 운영 매니저는 '내 담당만' 보기와 답 쓰러 가기(`/interests`), 영업팀장은 지정받은 질문만(보낸 사람 가림).
쓴 답은 기존 답변 모음(`/api/answers`)에 저장되고, 승인된 답이 달리면 초안이 '답변 필요'를 벗어나 지정이 끝난다 (끝남은 초안 상태로 계산).

## 갈아 끼우기 `consent/install.py`

서버 시작(lifespan)에서 `install()` 이 한 번 불린다. 김선화 코드의 함수 이름·파일은 그대로이고, 그 자리에서 내 판단이 먼저 돈다.
`REAX_CONSENT_POLICY=legacy` 이면 아무것도 바꾸지 않아 김선화 원래 동작이 그대로 나온다. 바꿔 끼운 자리는 로그에 한 줄씩 남고, 대상 함수가 없으면 서버를 멈추지 않고 경고만 남긴다.

| 내 요구사항 | 김선화 쪽 자리 |
|---|---|
| FR-108 발송 직전 재확인 (사유 이름 표시) | `communications.batch._recheck` |
| FR-099 승인할 때도 재검사 · FR-199 답변 메일 한 통씩 승인 | `batch.approve_batch`, `thank_you.approve_draft` |
| FR-101·105 미동의자 질문 답변 스위치 | `communications.service._individual_content` |
| FR-106 ① 제외 사유 공통 이름 | `draft_writer.write_thank_you/custom/answer/regular/newsletter` |
| FR-106 ④ 감사 메일 누락 알림에서 제외자 빼기 | `communications.thank_you.monitor` |
| FR-107 같은 사람의 동의가 다르면 최신 날짜 우선 | `participants.b_view.ParticipantView.__post_init__` |
| FR-113 대표·임원 직함(연락 기준)으로 한 통씩 확인 | `communications.service.individual_reasons` |

## 마이그레이션

`0011_contact_criteria` (연락 기준·이력·변경 요청), `0012_answer_assignments` (답변 담당). 다른 브랜치의 0010·0011 과 합칠 때 번호를 다시 맞춘다.

## 테스트

`backend/tests/test_consent_rules.py`(판단표, DB 없음), `test_contact_criteria.py`, `test_consent_install.py`, `test_consent_exclusions.py`, `test_consent_gaps.py`. 화면은 `frontend/src/app/contact-criteria/contact-criteria.test.tsx`, `frontend/src/app/answer-assignments/answer-assignments.test.tsx`.
