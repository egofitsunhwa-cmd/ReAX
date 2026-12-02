# C 파트 — 영업 인계 규칙 · 후보 · 맡기 (한지원)

기준: 노션 요구사항 정리(담당자 한지원) · 권한정책 v0.9 5.1 · 2026-12-02 결정.
규칙 값은 `data/reference/sales_lead_rules.json`, 판정 코드는 `backend/app/rules/lead_rules.py`.
B의 임시 규칙 `backend/app/rules/sales_rules.py` 는 지우지 않았고, `sales/service.py` 가 C 규칙을 쓰도록 연결만 바꿨다.

## 판정 규칙 (FR-126~138)

| 순위 | 조건 | 넘어가는 방식 | 근거 |
|:---:|---|---|---|
| 1 | 직접 요청 (견적·소개서·미팅, 과거 연락·현장 메모) | 바로 인계 (자동) | FR-127 |
| 2 | 설문 Q7 연락 희망 | 바로 인계 (자동) | FR-128 |
| 3 | 설문 Q6 도입 `예`·`검토 중` | 영업 후보 → 영업팀 `맡기` | FR-129 |
| 4 | 결정권자 재참석 (임원 직함 + 실제 참석 2회 이상) | 바로 인계 (자동) | FR-133 |
| 5 | 구체적 질문 (B의 도입 의도 신호) | 영업 후보 | FR-130 (판정은 B) |
| 5 | 임원 첫 참석 | 영업 후보 | 요구사항 밖 추가 (번호 미정) |
| 5 | 재참석 (임원 아님, 실제 참석 2회 이상) | 영업 후보 | 요구사항 밖 추가 (번호 미정) |

- 여러 조건에 걸리면 가장 높은 순위 하나 (`priority` = `"N순위"`), 근거(`basis`)는 모두 남긴다 (FR-134·135).
- 임원 직함: 대표, 대표이사, CEO, 부사장, 전무, 상무, CTO (FR-105 연락 기준과 같은 목록).
- 참석 횟수는 실제 참석만 센다. 신청만 하고 오지 않은 행사는 빼고, 같은 사람(이메일)은 하나로 본다 (FR-131).
- 기한(`due_date`): 바로 인계는 행사일 + 영업일 2일, 맡긴 후보는 맡은 날 + 영업일 1일. 그때까지 `인계 대기`면 `overdue` (FR-143 놓친 고객). [가정]
- 인계 목록 정렬: 순위 → 기한 (FR-134).

## API

| 메서드 · 경로 | 권한 | 설명 |
|---|---|---|
| `GET /api/sales/candidates?event_id=` | 세 역할 | 아직 넘어가지 않은 영업 후보. 순위 → 행사일 → 이름 순. 저장하지 않고 요청마다 계산 |
| `POST /api/sales/candidates/take` `{participant_id, event_id}` | 영업팀장 | 후보 맡기 → 인계 목록에 `인계 대기`로 추가 (201). 이미 넘어간 고객·후보 아님 409, 참석 기록 없음 404 |
| `POST /api/sales/handoffs/manual` `{participant_id, event_id, reason}` | 본부장·매니저 | **매니저 판단으로 넘기기** (요구사항 밖 추가, 권한정책 v0.9 5.1). 조건에 안 맞아도 넘길 수 있고 불참자도 가능. 이유 필수(빈 값 422), 상태 `영업팀 요청`, 유형 맨 앞 `매니저 판단`. 다른 조건에도 걸리면 그 순위, 없으면 5순위 [가정]. 기한은 넘긴 날 + 영업일 1일. 이미 넘어간 고객 409 |
| `POST /api/sales/handoffs/build` (B) | 본부장·매니저 | 이제 C 규칙으로 판정하고 **바로 인계 건만** 인계 목록에 넣는다 |

응답 예 (`GET /api/sales/candidates`)

```json
[{"participant_id": "…", "event_id": "E01", "event_name": "…", "event_date": "2026-09-10",
  "name": "…", "company": "…", "job_title": "CEO",
  "lead_types": ["임원 첫 참석"], "priority": "5순위", "rank": 5,
  "basis": ["CEO · 첫 참석 (FR-132, 요구사항 밖 추가)"]}]
```

## 영업 상태 규칙 (FR-141·143·214, 권한정책 v0.9 5.3)

상태 이름은 B의 `HANDOFF_STATUSES` 그대로: `인계 대기` → `연락 완료` → `견적 요청` / `미팅 확정`, 그 밖에 `보류` · `종료` · `영업팀 요청`.
규칙 코드는 `backend/app/modules/sales/status_rules.py`, 테이블은 마이그레이션 `0010` (`sales_status_changes`, `sales_inquiries`).

| 규칙 | 적용 |
|---|---|
| 상태는 영업팀이 바꾼다. 매니저·본부장은 `영업팀 요청`만 | `PATCH .../status` 에서 매니저·본부장이 다른 상태로 바꾸면 403 |
| `종료`는 이유 필수 | 상태 변경은 `note`, 결과 입력(`진행 안 함`)은 `memo` 가 비면 422 |
| `보류`는 다시 연락할 날 필수 (오늘 이후) | `follow_up_date` 가 없거나 지난 날이면 422. 그날이 되면 `GET /api/sales/follow-ups` 에 나온다 |
| `견적 요청`·`미팅 확정`이 되면 문의 실적에 자동으로 한 번 | 고객(참가자)당 1건. 견적 요청 뒤 미팅 확정이 돼도 처음 것만 (문의일 = 결과 입력의 연락일 또는 상태 바꾼 날) |
| 모든 변경을 이력으로 | `GET /api/sales/handoffs/{id}/status-history` (누가·역할·언제·이전→새·메모·보류 날짜) |

B 코드 연결: `sales/service.py` 의 `add_result`·`set_status` 에 규칙 검사·기록 호출, `router.py` 의 `ResultIn`·`StatusIn` 에 `follow_up_date` 추가.

> 마이그레이션 번호: develop 의 `0008`(감사 메일 자동 발송)·`0009`(초안 기한) 다음인 `0010`.

## 문의 실적 (FR-145~147)

`GET /api/reports/inquiries` — 세 역할. 코드 `backend/app/modules/reporting/inquiries.py`.

- FR-145 `견적 요청`·`미팅 확정`만 문의. 고객당 1건 (상태 규칙이 `sales_inquiries` 에 자동 기록).
- FR-146 소개서 요청·일반 질문은 세지 않는다.
- FR-147 문의일 이전(당일 포함)에 **실제로 참석한** 행사 중 가장 최근 행사의 성과. 불참·문의일 이후 행사는 제외, 없으면 `귀속 행사 없음`.
- 영업팀에는 이름 없는 숫자만, 매니저·본부장에는 사람별 목록도 (권한정책 v0.9 5.4).

```json
{"total": 1, "companies": 1,
 "by_event": [{"event_id": "E01", "event_name": "…", "event_date": "2026-09-10", "inquiries": 1, "companies": 1}],
 "items": [{"inquiry_type": "견적 요청", "inquiry_date": "2026-10-02", "event_id": "E01",
            "participant_id": "…", "name": "…", "company": "…"}]}
```

## 인계 시점 · 역할별 이력 · 연락처 (FR-136·137·144·128)

- **FR-136·137 자동 인계:** 명단 업로드(`/api/events/{id}/roster`), 설문 업로드(`/api/surveys/import`), 현장 메모 저장 뒤 백그라운드에서 `leads.auto_handoff` 가 판정해 바로 인계 건을 넣는다. 관심사 자동 분석 다음 순서. 실패해도 업로드는 성공, `REAX_AUTO_HANDOFF=0` 이면 끔. 버튼(`/handoffs/build`)은 그대로 남겨 다시 돌릴 때 쓴다.
- **FR-144 역할별 이력:** `GET /api/sales/handoffs/{id}/results` 는 영업팀에 전체, 매니저·본부장에는 `id · outcome · status_after · contacted_at · recorded_by · recorded_at` 만 (메모·약속·방법 제외, 권한정책 v0.9 5.3). 목록·상세에 `status_changed_at`(마지막으로 상태를 바꾼 때), 상세에 `status_note`(한 줄 메모).
- **FR-128 연락처:** 이메일 없는 연락 희망 응답은 참가자와 연결되지 않아 A의 `GET /api/surveys/contact-check`(연락처 확인 필요)에 남고 인계되지 않는다. 이메일이 확인돼 설문을 다시 올리면 자동 인계가 돈다.

## 다시 판정 · 인계 누락 (FR-143)

- 자동 인계가 다시 돌아도 사람이 넘긴 표시(`매니저 판단`, `영업팀이 맡음`)와 처음 정한 기한은 지우지 않는다. 새 조건이 생기면 근거를 더하고 순위는 더 높은 쪽 (`lead_rules.keep_handover`).
- `GET /api/sales/missing?event_id=` (본부장·매니저): 바로 인계 조건에 맞는데 인계 목록에 없는 사람. 자동 인계가 실패했을 때만 나오고 평소에는 빈 목록.
