# 승인 흐름 API (C 파트 · FR-109~120)

메일 초안(B의 `drafts`)을 **승인 요청 → 승인 대기 → 승인(발송 대기) / 반려**로 움직인다.
초안 테이블은 고치지 않고 `approval_requests`·`approval_delegations`·`approval_logs`(마이그레이션 0010)에 단계와 기록을 둔다.
승인되면 초안의 `approved_by`·`approved_at`을 채우고, 문안이 바뀌면 B 코드가 이 값을 비운다 → 다시 요청.

- 기준 문서: 권한정책 v0.9 3장·4.1·4.2, 메일정책 v1.0 §6, 노션 요구사항 FR-109~120 (2026-12-02 확정)
- 인증: 지금은 팀 공통 `X-Role`(head | ops | sales) · `X-User` 헤더 (`app/security/roles.py`)
- 영업팀(`sales`)은 이 API를 쓰지 않는다 (403)

## 메일 종류 `kind`

| 값 | 화면 이름 | 비고 |
|---|---|---|
| `thank_you` | 감사 메일 | |
| `custom` | 맞춤 연락 | |
| `answer` | 답변 메일 | 미동의 참석자에게 가는 `custom` 초안. 항상 한 통씩 확인 |
| `regular` | 2주 글 | |

## 단계 `stage`

| 값 | 화면 이름 | 뜻 |
|---|---|---|
| `pending` | 승인 대기 | 요청됨 |
| `approved` | 발송 대기 | 승인됨 (FR-123: "승인 완료"를 따로 두지 않음) |
| `rejected` | 반려 | 고친 뒤 다시 요청해야 함 |

## 누가 무엇을

| 할 일 | 본부장 `head` | 운영 매니저 `ops` |
|---|:-:|:-:|
| 승인 요청, 승인 대기 목록·기록 보기 | ○ | ○ |
| 승인·반려 | ○ | 맡긴 기간·종류에만 (본부장 대신 승인) |
| 승인 취소 (보내기 전) | ○ | × |
| 승인 맡기기·취소 | ○ | × |

## 엔드포인트

| 메서드 · 경로 | FR | 설명 |
|---|---|---|
| `POST /api/approvals/requests` `{draft_ids}` | 109 | 준비 완료(`ready`) 초안만 승인 대기로. 답변 필요·막힘·제외·발송됨·이미 대기·반려 후 미수정은 건너뛰고 `results`에 이유 |
| `GET /api/approvals?kind=&event_id=` | 110·118 | 승인 대기 목록. `summary`(전체·한 통씩·지연·종류별·다시 요청 필요), `groups`(행사+종류 묶음: count·batch·individual), `items`, `rejected`(반려 탭: 이유·반려한 사람·고쳤는지 `fixed`) |
| `POST /api/approvals/approve` `{draft_ids}` | 112~114 | 체크한 메일 승인. **하나라도 안 되면 하나도 승인 안 함**(409 + `problems`). 한 통씩 메일은 혼자만 |
| `POST /api/approvals/approve-group` `{event_id, kind, exclude_draft_ids, dry_run}` | 111·112 | 행사+종류 묶음 승인. 한 통씩 메일과 체크 푼 메일은 빠짐. `dry_run=true`면 확인 창 내용(`will_approve`, `left_out`, `can_approve`)만 |
| `POST /api/approvals/{draft_id}/reject` `{reason}` | 117 | 반려 (이유 필수, 한 통씩) |
| `POST /api/approvals/{draft_id}/cancel` `{reason}` | 116 | 본부장이 보내기 전 승인 취소 → 승인 대기 |
| `GET /api/approvals/logs?limit=` | 120 | 최근 승인 이력 (H-08 ④) |
| `GET /api/approvals/permissions` | 115 | 지금 사용자가 종류별로 묶음·한 통씩 승인 가능한지, 본부장 대신인지, 지금 유효한 맡긴 기간 (화면 버튼용, 서버는 승인할 때 다시 확인) |
| `GET /api/approvals/{draft_id}/history` | 120 | 요청·승인·반려·취소 기록 (고칠 수 없음) |
| `GET /api/approvals/delegations` | 115 | 맡긴 기록 (`active` = 지금 유효) |
| `POST /api/approvals/delegations` `{kinds, start_date, end_date, include_individual, delegate}` | 115·116 | 본부장이 승인 맡기기. `delegate` 비우면 운영 매니저 누구나 |
| `POST /api/approvals/delegations/{id}/cancel` | 115 | 맡기기 취소 |

## 규칙 요약

- **한 통씩 확인할 메일**(FR-113·114): 대표·임원, 설문 연락 희망, 글쓰기 기준 경고 — B의 `individual_reasons` 그대로 — 와 답변 메일. 묶음 승인에서 자동으로 빠진다.
- **영업 진행 중 보류**(메일정책 §3.2·§7, 권한정책 v0.9 §5.2): 그 행사로 영업팀에 넘어간 고객(`sales_handoffs`의 participant_id **와 event_id 가 둘 다 같을 때**, 사람 × 행사)의 맞춤 연락·답변 메일은 `sales_hold=true`, 이유 `보류 · 영업팀에 넘어감`(consent 사유 문구와 같음). 묶음에서 빠지고, 매니저는 맡긴 기간이어도 승인 못 함. **본부장만 한 통씩** 승인하며 기록에 `영업 중이지만 보내기`가 남는다. 승인한 뒤 넘어가면 `can_send`가 막는다. 다른 행사의 맞춤·답변 메일과 감사 메일·2주 글·뉴스레터는 그대로 (12-02 결정: 영업팀은 그 행사 건만 맡고, 다른 행사 연락은 평소대로 받는다).
- **발송 조건 재검증**(FR-108): 승인 직전에 참석·이메일·수신 동의(맞춤 연락)를 다시 본다. 요청한 뒤 바뀐 메일은 `발송 조건 재검증: 불참으로 바뀜` 같은 이유로 승인하지 않는다.
- **승인 화면 표시 정보**(FR-205): 목록 항목에 `personalization`(이렇게 맞춰 쓴 이유: 질문·관심 분야·지난 기록), 정책 검사 결과, 기한을 함께 준다.
- **메일 종류**: B 코드가 만드는 `answer`(답변 메일)·`newsletter`(뉴스레터)도 그대로 받는다. 화면 탭은 `answer`를 맞춤 연락, `newsletter`를 정기 콘텐츠에 넣는다.
- **문안이 바뀌면 다시 승인**: 요청·승인 때의 초안 버전과 지금 버전이 다르면 목록에서 빠지고 `needs_re_request`로 센다.
- **보낼 수 있는가**(FR-119): `app.workflows.approval.can_send(db, draft)` — 승인됐고, 승인 뒤 안 바뀌었고, 아직 안 보냄. 가상 발송(FR-122)을 만들 때 이 함수로 막는다.
- **기록**(FR-120): 묶음 승인도 메일마다 `묶음 승인 · 행사 · 종류 · N통`, 대리 승인은 `본부장 대신 승인`으로 남는다.

## 화면: H-08 승인 큐

- 주소 `/approvals` — `frontend/src/app/approvals/page.tsx`, 내용은 `frontend/src/features/approvals/`
- ① 승인 권한 배너(맡긴 기간) ② 유형별 탭(전체·감사·맞춤·개별·정기·반려) ③ 행사별 묶음(펼치면 한 통씩·체크 풀기) + 한 통씩 확인 목록(유형·메일·대상·승인 방식 공통/일괄/개별·검사·요청자·기한 D-n·미리보기·승인/반려) ④ 최근 승인 이력
- 승인 확인 창(승인할 통수, 빠진 메일과 이유, [승인 후 발송 대기로]), 반려 창(이유 필수), 미리보기 창(B 미리보기 API)
- 운영 매니저는 평소 "본부장 승인 대기"로 보기만, 맡긴 동안엔 "대리 승인"
- 팀 화면 뼈대(Next.js·Tailwind·shadcn/ui)가 아직 develop 에 없어, 화면 파일만 올린다. 쓰는 UI 부품: `@/components/ui/{badge,button,checkbox,dialog,tabs,textarea}`, `/api` 는 뼈대의 프록시(또는 rewrites)로 FastAPI 에 연결한다고 가정
- 로그인 전 임시: `api.ts` 가 `X-Role`·`X-User` 헤더를 붙이고, 개발 모드에서만 화면 위에 역할 바꾸기 버튼이 보인다

## 김선화(B) 코드와의 관계

- 감사 메일의 기존 `POST /api/thank-you/{event_id}/approve`·`POST /api/drafts/{id}/approve`(본부장, 요청 단계 없이 승인)는 그대로 두었다. 같은 `approved_at`을 쓰므로 가상 발송은 둘 다 인정한다. 화면을 붙일 때 이 흐름 하나로 합칠지 함께 정한다.
- 시각·기한·지연 표시는 B의 `schedule`·`thank_you.delay_reason`을 그대로 쓴다.

---

# 발송 일정 API (C 파트 · H-09 · FR-121·122·123·125)

마이그레이션 0011(`approval_alert_mails`, `approval_alerts`). 예정 시각·최대 기한은 B 코드(`schedule.py`, `data/reference/send_schedule.json`)가 초안에 넣은 `scheduled_send_at`·`deadline_at`을 그대로 쓴다.

| 메서드 · 경로 | FR | 설명 |
|---|---|---|
| `GET /api/sending/schedule?start=&days=7` | 121 | 주간 일정: 날짜 → 메일 종류·행사/회차 묶음 → 예정 시각, 통수, 상태별 수, 칩 수. 기본은 기준일이 있는 주 월요일부터 |
| `GET /api/sending/items?day=&kind=&event_id=&issue_date=&state=` | 123 | 메일별 상태와 칩 |
| `POST /api/sending/simulate` `{draft_ids?}` | 122·119·108 | 시뮬레이션 실행 (본부장·운영 매니저). 예정 시각이 된 **승인된** 메일만 가상 발송. 막힌 메일은 `blocked`에 이유 |
| `GET /api/sending/alerts` | 125 | 승인 지연 알림 메일 목록(제목·미리보기 본문 `body`·받는 사람)과 메일별 단계·기한·처리 결과 |
| `POST /api/sending/alerts/run` | 125 | 지금 알림 점검 (서버도 `REAX_APPROVAL_ALERT_INTERVAL`초마다 점검, `REAX_APPROVAL_ALERTS=0`이면 끔) |

**상태 (FR-123)**: 답변 필요 → 초안 → 승인 대기 → (반려) → 발송 대기 → 가상 발송 완료 / 보류(영업팀에 넘어감) / 제외. "승인 완료"는 따로 없음.
**칩**: D-1 · 오늘 · 승인 지연 · 발송 지연 (B `delay_reason`) · 기한 지남 (행사 후 7일) · 발송 막힘: 이유 · 승인 불가: 이유.

**가상 발송 규칙 (FR-122)**
- 승인되지 않은 메일은 기한이 지나도 보내지 않는다 (자동 승인 없음).
- 승인 큐로 승인된 메일은 `can_send`(승인 뒤 안 바뀜, 영업 진행 중이면 '영업 중이지만 보내기')를 통과해야 한다. B 화면에서 바로 승인된 메일도 영업 진행 중이면 보내지 않는다.
- 행사 후 7일이 지난 메일은 보내지 않는다 (FR-070).
- 보내기 직전 재검증 (FR-108): 이메일 형식, 참석, 이메일 변경, 맞춤 연락은 동의, 답변 메일은 미동의, 2주 글·뉴스레터는 동의자·구독자인지.
- 막히면 승인을 지우지 않고 상태는 발송 대기 + `발송 막힘: 이유` 칩, 기록에 `send_blocked` (같은 이유는 한 번만).
- 보내면 `sent_at` 기록 + 승인 기록에 `send`(가상 발송 완료).

**승인 지연 알림 (FR-125)**: 승인 대기 메일의 기한 = 예정 발송 시각. 하루 전(또는 요청 때 이미 하루도 안 남았으면 그날) 1번, 기한이 지나면 1번 → 메일당 최대 2번. 같은 날 생긴 알림은 한 통으로 묶어 본부장·운영 매니저에게 가상 발송. 처리 결과: 승인됨 / 반려됨 / 아직 대기 / 보냄.

**B 코드와 겹치는 것 · 바꿔 끼우기 (2026-12-02 한지원 결정)**
- **기본은 김선화(B) 발송**: 감사 메일 예약 자동 발송(FR-059, 메일정책 §1·§6, `REAX_AUTO_SEND`)과 B의 가상 발송 버튼(`/api/thank-you/{event_id}/virtual-send`, `/api/drafts/virtual-send-batch`)을 그대로 쓴다.
- **C 발송으로 바꾸려면** (예: 영업 진행 중 보류·승인 뒤 변경 규칙까지 발송 단계에서 지켜야 할 때): `REAX_AUTO_SEND=0` 으로 B 자동 발송을 끄고, 화면의 발송 버튼을 `POST /api/sending/simulate` 로 연결한다. 코드 수정 없이 설정과 버튼 연결만 바꾼다.
- 차이: B 발송은 `approved_at`만 보고 본부장만 실행한다. C 발송은 승인 큐 규칙(`can_send`)·영업 진행 중 보류·발송 직전 재검증을 거치고 매니저도 실행한다. 정책표 FR-123은 "자동 발송 없음, 매니저도 실행"이라 B와 다르다 → 팀과 확인.
- 일정·상태·알림(`/api/sending/schedule`, `/items`, `/alerts`)은 어느 발송을 쓰든 같은 `sent_at`·`approved_at`을 보므로 그대로 맞는다.