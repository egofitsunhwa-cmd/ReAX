# B 파트 API · 요구사항 매핑 (담당: 김선화)

관심사 분석 · 발행 글 추천 · 감사/맞춤/격주 콘텐츠 문안 · 글쓰기 기준 · 미리보기/수정 · 영업 인계 목록/결과 입력.
화면은 아직 없고 API로 제공합니다. (`/docs`에서 바로 호출 가능)

## 실행 (브랜치 `feature/ai-engine`, `feature/data-pipeline` 기반)

```bash
# 1) 공통 패키지 (README) + B 패키지
python -m pip install 'alembic==1.20.1' 'SQLAlchemy==2.1.9' 'psycopg[binary]==3.3.9' 'openpyxl>=3.1,<4'
python -m pip install -r backend/requirements-b.txt

# 2) 로컬 PostgreSQL 빈 DB → A 데이터 적재 → B 데모 생성
export DATABASE_URL='postgresql+psycopg://reax:local_password@127.0.0.1:5432/reax_demo'
python scripts/seed_demo_data.py        # 0001~0003 마이그레이션 + 행사·참가자·설문·연락
python scripts/seed_b_demo.py           # 0004 마이그레이션 + 발행 글·관심사·초안·영업 인계 (--reset-b 로 B만 다시)

# 3) API 서버
cd backend && uvicorn app.main:app --reload   # http://localhost:8000/docs

# 4) 테스트 (테스트 전용 DB, 이름에 test 필수 — 실행할 때마다 비우고 다시 만듦)
export TEST_DATABASE_URL='postgresql+psycopg://reax:local_password@127.0.0.1:5432/reax_test'
python -m pytest ai/tests backend/tests -q
python -m evaluation.evaluators.eval_interest
```

| 환경 변수 | 기본값 | 설명 |
|---|---|---|
| `DATABASE_URL` | (필수) | 팀 공통 PostgreSQL 접속 주소 |
| `TEST_DATABASE_URL` | 없음 | API 통합 테스트용 별도 DB. 없으면 해당 테스트는 건너뜀 |
| `REAX_AS_OF` | (비우면 서울 기준 실제 오늘) | 기준일 (NFR-031). 시연에서 날짜를 고정할 때만 넣는다. 발송 기준일·발행일 검증 |
| `OPENAI_API_KEY` | 없음 | 저장소 `.env` 에서 자동으로 읽음. 있으면 관심사 에이전트·문장 다듬기(LLM) 사용 (기본 모델 `gpt-4.1-mini`) |
| `ANTHROPIC_API_KEY` | 없음 | OpenAI 키가 없을 때만 Anthropic 사용 (`REAX_LLM_PROVIDER` 로 지정 가능) |
| `REAX_LLM_MODEL` | 공급자별 기본값 | 모델 교체 (NFR-026) |
| `REAX_DISABLE_LLM` | 없음 | `1` 이면 키가 있어도 LLM을 쓰지 않음 (테스트·오프라인) |
| `REAX_AUTO_ANALYZE` | `1` | `0` 이면 명단·설문 업로드 뒤 자동 관심사 분석을 하지 않음 |

**권한 헤더**: `X-Role: head | ops | sales`, `X-User: <영문 ID>` (HTTP 헤더는 ASCII만 가능). 인증(FR-169, feature/security)이 붙으면 `backend/app/security/roles.py`의 `get_actor`만 바꿉니다.

**DB 구조**: A의 테이블(`app/db/schema.py`, Core)과 B의 테이블(ORM, `app/modules/{content,communications,sales}/models.py`)이 같은 `metadata`를 씁니다. B 테이블은 `backend/alembic/versions/0004_add_b_part_tables.py`, 누적 관심사 프로필(`interest_profiles`)은 `0005_add_interest_profiles.py`, 입력 지문·LLM 결과 캐시(`llm_analysis_cache`)는 `0006_profile_input_hash_and_llm_cache.py`. B는 A의 테이블을 읽기만 합니다 (`app/modules/participants/b_view.py`).

## 엔드포인트

| 메서드 · 경로 | 역할 | 요구사항 |
|---|---|---|
| `GET /api/content/articles?q&topic&audience&channel&date_from&date_to` | 전체 | FR-044 검색, FR-045 메타데이터, FR-056 기간별 조회 |
| `POST /api/content/articles` | 본부장·운영 | FR-056 신규 등록. 미래 발행일·체계 밖 주제는 `needs_check`(추천 제외, FR-194) |
| `POST /api/interests/run?event_id` | 본부장·운영 | FR-036~041 관심사 분석·저장 (Q-01) |
| `GET /api/interests?event_id&topic&needs_review` | 본부장·운영 | FR-041·042 근거 포함 |
| `GET /api/interests/{pid}/{event}` | 전체 (영업팀장은 인계 대상만) | FR-042, FR-175·191 |
| `PATCH /api/interests/{pid}/{event}` | 본부장·운영 | FR-043 수정 + 이력, 추천 글 재계산 |
| `GET /api/interests/unmet` | 본부장·운영 | FR-051 미충족 관심사, 새 주제 제안 |
| `POST /api/interest-profiles/run?participant_id&event_id&send_date&force` | 본부장·운영 | 참가자별 **누적** 관심사 프로필 생성·저장 (사전 질문·설문·참석 이력 전체). **입력이 달라진 사람(새 신청자 포함)만** 분석, `force=true` 면 전체. LLM 실패 시 이전 정상 결과 유지 |
| `GET /api/interest-profiles?needs_review&interest_id` | 본부장·운영 | 프로필 목록 (검토 필요·핵심 관심사 ID 필터) |
| `GET /api/interest-profiles/{pid}` | 전체 (영업팀장은 인계 대상만) | 관심사별 근거(기록 ID·원문 인용·행사)·질문/설문 수·반복 여부·날짜 간격·참석 수·도입 의향(Q6)·연락 희망(Q7) |
| `POST /api/drafts/generate` `{kind, event_id | issue_date}` | 본부장·운영 | FR-057 감사, FR-064 맞춤, FR-076 정기 |
| `GET /api/drafts?kind&event_id&status&issue_date` | 본부장·운영 | 상태: `ready` `needs_answer` `blocked` `excluded` |
| `GET /api/drafts/{id}/preview` | 본부장·운영 | FR-098 수신자·제목·본문·링크·발신 명의 (개인정보 결합 NFR-006) |
| `PATCH /api/drafts/{id}` | 본부장·운영 | FR-096 수정 → 정책 재검사, 제품명 자동 교정 |
| `POST /api/drafts/{id}/regenerate?polish=false` | 본부장·운영 | FR-097 재생성 (polish=true: LLM 다듬기, 위반 시 원문 유지) |
| `GET /api/drafts/{id}/revisions` | 본부장·운영 | FR-193 수정 이력 |
| `POST /api/policy/check` | 전체 | FR-095 글쓰기·수신 동의 정책 검사 |
| `POST /api/answers` · `GET /api/answers` | 운영·영업 작성 | FR-197 답변 작성, FR-196 현장 답변자 |
| `POST /api/answers/{id}/approve` | 본부장 | FR-197 승인 → FR-195 같은 질문 초안 자동 갱신 |
| `POST /api/sales/handoffs/build?event_id` | 본부장·운영 | 인계 후보 생성 (**임시 규칙**, 아래 참고) |
| `GET /api/sales/handoffs?status&priority&event_id&overdue` | 전체 | FR-139 인계 목록 (우선순위·기한 순, 기한 초과 표시) |
| `GET /api/sales/handoffs/{id}` | 전체 | FR-212 전달 양식 (행사·질문·누가 어떤 답·설문·관심사·추천 글·과거 연락) |
| `POST /api/sales/handoffs/{id}/results` | **영업팀장만** | FR-140 결과, FR-141 상태, FR-142 후속 약속(담당·기한 필수), FR-176 |
| `GET /api/sales/handoffs/{id}/results` | 전체 | FR-144 연락 이력 |
| `PATCH /api/sales/handoffs/{id}/status` | 상태별 | FR-141, FR-214 `영업팀 요청`은 운영 매니저·본부장만 |

### 새 행사·신청자가 추가될 때 (자동 분석)

`POST /api/events/{id}/roster`(명단)와 `POST /api/surveys/import`(설문) 업로드가 끝나면 **응답 후 백그라운드**에서 관심사 분석이 자동으로 실행된다.
1. 행사 단위 관심사(`interest_records`)를 만들고, 2. 참가자 누적 프로필(`interest_profiles`)을 만든다. 분석에 실패해도 업로드는 성공하고 이전 결과가 유지된다.
- **변경분만 분석**: 프로필에 입력 지문(`input_hash`: 질문·설문·참석·직함·행사 + 분류 사전 버전)을 저장해 같으면 건너뛴다. 기존 참가자가 새 행사에 신청하거나 설문이 늘면 그 사람만 다시 분석한다. 이전 분석이 LLM 실패였다면 다음 실행에서 재시도한다.
- **LLM 결과 재사용**: 같은 입력(모델·프롬프트·질문)은 `llm_analysis_cache` 에서 가져와 다시 호출하지 않는다 (비용 절감, 결과 흔들림 방지).
- 끄려면 `REAX_AUTO_ANALYZE=0`. 수동으로는 `POST /api/interest-profiles/run?event_id=E07` 처럼 호출한다.

### 요구사항 FR-043~051 구현 현황 (관심사 수정·글 추천)

| FR | 구현 |
|---|---|
| 043 관심사 수정 | `PATCH /api/interests/{pid}/{event}` 로 수정하면 수정 이력을 남기고 추천 글을 다시 계산한다. **누적 프로필에도 반영**되어 수정한 관심사가 핵심 관심사(`manually_set`, `edited_by`, `edit_note`)가 되며 AI 분류와 근거는 보존된다. 재분석해도 수정은 유지된다 |
| 044 발행 글 검색 | `GET /api/content/articles?q&topic&audience&channel&date_from&date_to` |
| 045 메타데이터 | 제목·주제·대상 독자·발행일·링크·채널 + `status`(`active`/`needs_check`). 등록은 `POST /api/content/articles` |
| 046 관심사 기반 | 대표 관심사와 같은 주제이고 발송 기준일 이전에 발행된 글만 후보. **발행 글은 제목만 있어** 제목 유사도로 후보를 고르고, 애매하면 에이전트가 판단한다. 제목에 질문의 대상과 답의 종류가 드러날 때만 "글로 안내 가능"으로 본다 (보수적) |
| 047 대상 독자 | 직함 → 대상 독자가 같은 글에 가산점 (규칙 점수 0.2) |
| 048 질문 기반 | 질문-제목 유사도(0.75)가 가장 큰 가중치. 유사도가 애매하거나 낮으면 에이전트가 후보 글을 보고 판단 |
| 049 추천 근거 | `recommendation.reason` (관심사 일치·유사도·대상 독자·발행일 또는 에이전트 판단 사유) |
| 050 관련 글 부재 | 주제에 글이 없거나, 에이전트가 후보 중 질문과 관련된 글이 없다고 판단하면 **추천하지 않음** (`article_id: null`, 담당자 답변 필요). 에이전트를 쓸 수 없을 때만 같은 주제 글을 참고용으로 남기고 확인 상태로 둔다 |
| 051 미충족 관심사 | `GET /api/interests/unmet` — 아래 참고 |

**담당자 필요 항목은 항상 남긴다**: 질문에 답하는 글이 없거나 제목만으로 판단할 수 없으면 추천을 비우더라도 결과를 숨기지 않고 `answer_status: 담당자 답변 필요`와 함께 `needs_review: true`, `review_reasons: ["담당자 답변 필요: …"]` 로 남긴다 → `GET /api/interests?needs_review=true` 로 조회.
- 담당자가 관심사 주제를 고쳐도 질문의 답이 생긴 것은 아니므로 계속 남는다. **답변을 승인**(`POST /api/answers/{id}/approve`)하면 같은 질문의 항목이 내려간다 (응답의 `resolved_interests`).
- 누적 프로필: 답변이 필요한 질문이 있으면 `requires_review: true`, `needs_answer_events` 에 행사를 표시한다. LLM 실패로 이전 결과를 유지할 때도 "재분석 필요"로 표시한다.
- `GET /api/interest-profiles/pending` — 분석이 필요한데 안 된 참가자(`no_profile` / `stale` / `llm_failed`). 자동 분석이 실패하거나 서버가 중간에 종료돼도 여기에 남는다.

**판단의 일관성**: 글이 질문에 답하는지는 질문과 후보 글만으로 정한다 (직함·설문·행사 유형은 LLM에 보내지 않음). 같은 질문은 누구에게나 같은 판단이 나오고 LLM 결과는 캐시를 공유한다. 호출 온도는 0.

`GET /api/interests/unmet` 응답 (콘텐츠 기획용):
```jsonc
{
  "답하는 글이 없는 질문": [{"question": "어느 부서부터 시작하는 것이 좋을까요?", "topic": "AI 도입 우선순위",
                          "participants": 13, "events": ["E01", "E04"],
                          "related_article": {"article_id": "A12", "title": "부서장 인터뷰에서 꼭 물어야 할 질문"}, "reason": "…"}],
  "주제별 미충족 질문 수": [["개발자 채용 평가", 20], ["AI 도입 우선순위", 17]],
  "추천 글 없는 관심사": [["임직원 AI 역량 진단", 5]],      // 관련 글을 찾지 못해 추천하지 않은 건수
  "발행 글이 없는 주제": [],
  "새 주제 제안": [], "분류하지 못한 참가자(예시)": []
}
```
담당자가 답변을 승인한 질문(`POST /api/answers/{id}/approve`)은 "글로 안내 가능"이 되어 이 목록에서 빠진다.

### 요구사항 FR-036~042 구현 현황

| FR | 구현 |
|---|---|
| 036 사전 질문 분석 | 확인 캐시 → 규칙 → (신뢰도 낮을 때) LLM. 세부 관심사·목적 포함 |
| 037 설문 Q5 분석 | 사전 주제와 같으면 규칙으로, 자유 서술이면 **질문·직함을 가린 채 LLM** 으로 분류 (추정 표시·검토 대상) |
| 038 직함 추론 | 직접 근거(질문·Q5)가 없을 때만 직함 → 대상 독자 → 주제로 추정 (`inferred`) |
| 039 행사 추론 | 위와 같은 조건에서 행사 유형별 기본 주제로 추정 (`inferred`) |
| 040 우선순위 | 사전 질문 → 설문 Q5 → 직함 → 참석 행사. 같은 조건이면 **연결된 유형의 행사 참석 횟수(`related_event_attended`)가 많은 관심사를 앞에** 둔다 |
| 041 분류 저장 | 행사 단위 `interest_records`, 참가자 단위 `interest_profiles` |
| 042 판단 근거 | `evidence[]` 에 기록 ID·원문 인용·행사·날짜, 직함·행사 추정은 `inferred_basis` |

### 누적 관심사 프로필 (참가자 단위)

행사 한 건이 아니라 한 사람의 전체 이력(사전 질문·설문 Q5/Q6/Q7·참석)을 묶어 관심사와 판단 근거를 낸다.
- 점수 없이 기록 수와 근거 유형(`explicit` 직접 표현 / `inferred` 맥락상 추정)만 낸다. 직함·행사 유형은 직접 근거가 없을 때만 추정 후보로 쓴다.
- 질문 제출일이 없어 행사일을 대리 날짜로 쓰고 `date_basis` 로 표시한다. 같은 문장이 여러 행사에 있으면 `repeated_records` 로 표시하되 독립 질문인지는 알 수 없다.
- 수치(질문 수·서로 다른 행사 수·날짜 간격·참석 수)는 LLM이 아니라 코드가 검증된 근거에서 계산한다. 근거의 기록 ID·인용문이 원문과 맞지 않으면 그 근거를 제외한다.
- 이름·이메일·회사명은 프로필과 LLM 입력에 넣지 않는다 (NFR-004·006). LLM 호출이 실패하면 이전에 저장된 정상 결과를 덮어쓰지 않는다.

```jsonc
// GET /api/interest-profiles/{participant_id}  (회원 조회 GET /api/participants/{id} 의 interest_profile 과 같은 내용)
{
  "participant_id": "…", "taxonomy_version": "0.1",
  "interests": [{
    "interest_id": "INT-07", "topic": "생성형 AI 보안·규정", "role": "primary",   // primary | secondary
    "evidence_type": "explicit",                                                // explicit | inferred
    "specific_interest": "사내 자료를 넣어도 되는지 기준이 있나요?", "purpose": null,
    "evidence": [{"record_id": "<신청 기록 ID>", "kind": "question", "event_id": "E02",
                  "quote": "사내 자료를 넣어도 되는지 기준이 있나요?",
                  "record_date": "2026-07-23", "date_basis": "event_date"}],
    "question_record_count": 2, "distinct_question_events": 2, "survey_count": 0,
    "repeated_records": true, "first_record_date": "2026-07-23", "last_record_date": "2026-09-10", "span_days": 49,
    "specificity": "general", "related_event_attended": 0,
    "inferred_basis": [], "requires_review": false, "review_reasons": []
  }],
  "unresolved": [], "new_topic_candidates": [],
  "engagement": {"registrations": 3, "attended": 2, "attendance_unknown": 0},
  "adoption_intent": {"status": "검토 중", "source_event_id": "E01", "record_id": "<response_id>", "record_date": "2026-07-09"},
  "contact_requested": {"requested": true, "source_event_id": "E01", "record_id": "<response_id>"},
  "engines": ["rules"], "llm_failed": false, "requires_review": false, "review_reasons": []
}
```

회원 조회 `GET /api/participants/{participant_id}` 응답에도 `interest_profile` 필드로 같은 내용이 들어간다. 분석 전이면 `null`.

## 감사 메일 운영 (FR-057~063) — 기준: 「메일 정책 v1.0」 §3.1

| 메서드 · 경로 | 권한 | 역할 |
|---|---|---|
| `POST /api/drafts/generate {kind: thank_you, event_id}` | 본부장·운영 | FR-057 **행사가 끝난 뒤에만**(종료 전이면 422), FR-058 참석자 전원·사람당 1통, FR-059 발송 예정 = 행사 다음 날 09:00(휴일이면 다음 영업일) |
| `GET/PUT /api/thank-you/{event}/materials-approval` | 본부장·운영 | FR-060 강사의 발표 자료 공유 승인. **승인된 행사에만** 자료 링크를 넣고, 승인이 바뀌면 초안을 다시 만든다(메일 승인은 풀림) |
| `POST /api/thank-you/{event}/approve` | 본부장 | 행사마다 문안 1번 승인. 대표·임원·연락 요청자·검사 경고 메일은 제외(한 통씩) |
| `POST /api/drafts/{id}/approve` | 본부장 | 한 통씩 승인. 준비 완료(ready)만 가능 |
| `GET /api/thank-you/monitor?event_id&only_issues` | 본부장·운영 | FR-062 미생성·일부 누락 탐지, FR-063 예정 시점 초과(`승인 지연`/`발송 지연`), 08:30 알림 대상 표시 |
| `POST /api/thank-you/{event}/virtual-send` | 본부장 | **가상 발송**: 승인된 초안 중 예정일이 된 것에 발송 처리 시각(`sent_at`)만 기록. 실제 메일은 보내지 않음(NFR-013) |
| `GET /api/drafts?kind=thank_you&overdue=true` | 본부장·운영 | 일정 초과 초안만. 초안 응답에 `scheduled_send_at` `sent_at` `approved_at` `delay_reason` `overdue` 추가 |

**일괄 선택 · 예약 자동 발송** (감사 메일, 메일 정책 §1: 승인된 것만, 자동 승인 없음)

| 메서드 · 경로 | 권한 | 역할 |
|---|---|---|
| `POST /api/thank-you/{event}/approve` `{draft_ids?}` | 본부장 | `draft_ids` 를 주면 **선택한 초안만** 승인. 대표·임원 등은 제외(`needs_individual`), 다른 행사 초안은 무시(`ignored`) |
| `POST /api/thank-you/{event}/virtual-send` `{draft_ids?}` | 본부장 | `draft_ids` 를 주면 선택한 초안만 가상 발송. 승인된 것 중 **예정 시각이 지난 것**만 나간다(`not_approved`·`not_due` 로 건수 안내) |
| `GET/PUT /api/thank-you/{event}/auto-send` | 조회 본부장·운영 / 변경 본부장 | 행사별 **예약 자동 발송** 켜기·끄기, 마지막 실행 시각·결과 |
| `POST /api/thank-you/auto-send/run` | 본부장 | 자동 발송 점검을 지금 한 번 실행 (스케줄러가 하는 일과 같음) |

- 서버가 `REAX_AUTO_SEND_INTERVAL`(초, 기본 60)마다 점검하고, 자동 발송이 켜진 행사에서 **승인된 초안 중 예정 시각이 지난 것**만 가상 발송한다. 승인하지 않으며, 승인 안 된 초안은 `승인 지연`으로 남는다. 서버가 꺼져 있던 동안 지난 예정은 다음 점검에서 처리된다. `REAX_AUTO_SEND=0` 이면 스케줄러를 켜지 않는다. 실제 메일은 보내지 않는다(NFR-013).
- 감사 메일 현황(`GET /api/thank-you/monitor`)에 `auto_send`(설정·마지막 실행) 가 포함된다.

- 설문 링크(FR-061)는 항상 넣고, 비어 있으면 승인할 수 없다(`blocked`). 발표 자료는 승인 전에는 문단 자체가 없고, 승인했는데 링크가 비면 막힌다.
- 이메일이 없거나 형식이 틀리면 어떤 초안이든 `blocked`(연락처 확인 필요). 재참석자에게는 "지난 ○○에 이어 이번 행사에도…" 한 문장이 들어간다.
- 보낸(가상) 초안은 수정·재생성할 수 없고, 다시 생성해도 덮어쓰지 않는다. 승인 없이 기한이 지나도 자동 승인·발송되지 않는다(정책 §1-1).
- 발송 일정 값은 `data/reference/send_schedule.json`(휴일 목록은 임시, 운영 전 확인). 정책 대조표: `docs/policy/mail-policy-conformance.md`.

## 로그인·권한 (FR-167~169, NFR-007·009)

세 역할(마케팅본부장 `head` · 행사 운영 매니저 `ops` · 영업팀장 `sales`)이 아이디·비밀번호로 로그인합니다.

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/api/auth/login` | `{login_id, password}` → `{token, expires_at, user}`. 아이디 없음·비밀번호 틀림·비활성 계정은 같은 `401` 문구, 5회 연속 실패 시 1분 잠금(`429`) |
| GET | `/api/auth/me` | 내 아이디·이름·역할 |

- 이후 모든 요청은 `Authorization: Bearer <token>`. 서버가 **매 요청마다** 서명·만료(기본 8시간)와 계정 상태(사용 중인지, 역할이 그대로인지)를 확인합니다. 계정을 끄면 이미 발급한 토큰도 바로 무효입니다.
- 비밀번호는 PBKDF2-HMAC-SHA256(60만 회, 사용자별 salt) 해시로만 저장. 토큰은 서버 비밀키 `REAX_AUTH_SECRET`(16자 이상)으로 서명하며, 비밀키가 없으면 로그인은 `503` 으로 닫힙니다.
- `X-Role` 헤더 방식은 **개발·테스트 전용**이며 `REAX_ALLOW_ROLE_HEADER=1` 일 때만 열립니다(기본 닫힘).
- 동일인 병합(`/api/participants/merge`)은 로그인한 **운영 매니저**의 토큰도 인정하고(기존 로컬 토큰도 그대로), 현장 메모는 로그인한 사용자의 아이디로 작성자가 기록됩니다.
- 계정 만들기: `DATABASE_URL=... python scripts/seed_users.py` (비밀번호는 임의 생성 후 한 번만 출력, 마이그레이션 `0010`).
- **남은 것**: A 파트의 조회 API(행사·참가자 목록 등)는 아직 로그인 없이 열려 있습니다. 어디까지 막을지는 팀 결정이 필요합니다. 비밀번호 변경·재설정, 계정 관리 화면은 없습니다.

## 맞춤 연락 · 답변 메일 · 2주 글 · 뉴스레터 (FR-064~085) — 기준: 「메일 정책 v1.0」 §2·3.2~3.6

| 종류(`kind`) | 받는 사람 | 일정 | 승인 단위 |
|---|---|---|---|
| `custom` 맞춤 연락 | 참석한 **수신 동의자 전원**(질문이 없어도, 맞는 글이 없으면 글 없이) | 행사 후 **영업일 3일째 09:00**(FR-069), **7일 안**에만(FR-070), 하루 전 알림 | 행사마다 |
| `answer` 답변 메일 | 참석한 **미동의 질문자** — 질문에 대한 답만, 서비스 소개·추천 글 없음, 현장에서 이미 답한 질문은 제외 | 맞춤 연락과 같음 | 행사마다 |
| `regular` 2주 글 | 수신 동의 참가자(이메일당 1통). **기존 구독자는 받지 않음** | 월요일 09:00, 직전 금요일 15:00 알림 | 회차마다 1번 |
| `newsletter` 뉴스레터 | 기존 구독자 + 수신 동의 참가자(같은 이메일은 한 통) | 매월 **첫째 월요일** 09:00, 전월 글 최대 5편, 모두 같은 내용 | 회차마다 1번 |

같은 날 2주 글과 뉴스레터를 모두 받을 사람은 **2주 글 한 통에 합쳐** 따로 만들지 않는다(§3.6).

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/api/drafts/generate` | `kind`: `custom`(동의자는 맞춤 연락, 미동의 질문자는 답변 메일을 함께 생성) · `regular` · `newsletter`(`issue_date`) |
| POST | `/api/drafts/approve-batch` | 본부장. `{kind, event_id \| issue_date, draft_ids?}` 문안 일괄(선택) 승인. 대표·임원 등은 한 통씩, 7일 지난 것은 승인 불가 |
| POST | `/api/drafts/virtual-send-batch` | 본부장. 승인된 초안 중 예정 시각이 된 것만 가상 발송. 미승인·7일 경과·직전 확인 불일치는 보내지 않음 |
| GET | `/api/drafts/batch/status` | 행사·회차 단위 현황: 승인 대기, 승인 지연, 기한 초과, 예정·기한·알림 시각 |
| GET | `/api/participants/{id}/contact-history` | FR-075 연락 이력: 보낸·준비한 메일, 질문과 답변, 과거 연락, **반복 연락 제한 여부** |

- **반복 연락 제한(FR-071)**: 다른 행사의 개별 연락(맞춤·답변)이 최근 30일(`send_schedule.json` `custom.repeat_block_days`) 안에 나갔으면 새 개별 초안은 `blocked` + 사유 `반복 연락 제한`. **회신 기록은 아직 연결되지 않아** 회신 없는 것으로 본다(`reply_tracking: false`) → 담당자가 확인하고 판단.
- 행사마다 개별 메일은 한 통(FR-073): 수신 동의가 바뀌면 이전 종류의 미발송 초안은 `excluded`.
- **2주 간격(FR-077)**: 이미 만든 다른 회차와 14일 미만이면 `422`. 같은 회차를 다시 만드는 것은 허용.
- **전달 이력(FR-085)**: `GET /api/participants/{id}/deliveries`, `GET /api/content/articles/{id}/deliveries`(참가자 아이디 기준, 이메일 미포함). `contact-history` 응답의 `deliveries` 에도 포함.
- 일정 기준 값은 `data/reference/send_schedule.json`(`custom`·`regular`·`newsletter`). 마이그레이션 `0009`(`drafts.deadline_at`).

## 상단바 검색 · 알림

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/api/search?q=` | 2글자 이상. 참가자(이름·회사·직함·이메일)·행사(ID·이름·유형)·메일(제목·받는 참가자 이름). 이메일은 가려서 반환, 구역마다 20건까지. **영업팀장은 넘겨받은 참가자만**(이메일 검색·행사·메일 없음, FR-175) |
| GET | `/api/notifications` | 역할별 "지금 처리해야 할 일"(0건은 제외, 급한 것 먼저). 본부장: 승인 대기 메일·연락 기준 변경 요청·승인 대기 답변·감사 메일 지연 행사 / 운영 매니저: 답이 필요한 질문·반려·재요청 메일·연락처 확인 설문·감사 메일 지연 행사 / 영업팀장: 미연락 인계·기한 지난 인계·지정된 질문 |

읽음 표시는 없고, 일을 처리하면 항목이 사라집니다. 상단 숫자는 처리할 일의 **종류 수**입니다.

## 문안 규칙 구현 위치

| 요구사항 | 구현 |
|---|---|
| FR-086 합니다체 · FR-087 호칭 · FR-088 목적 · FR-089 요청 1개 · FR-090 서비스명 · FR-091 과장 · FR-092 재촉 · FR-093 고객사/금액 · FR-094 느낌표·이모지 | `ai/validators/writing_policy.py` + `data/reference/writing_policy.json` |
| FR-057·058·060·061 감사 메일, FR-198 링크 없으면 승인 불가 | `ai/agents/draft_writer.py::write_thank_you` |
| FR-064~068 맞춤, FR-065 질문 먼저, FR-066 글 1편, FR-067 도입 안내(동의자만), FR-072 재참석 한 문장, FR-074 본부장 명의, FR-199 미동의자 답변 메일, FR-200 '이 메일에 답장해 주세요' | `write_custom` |
| FR-052 근거 기반 답변, FR-053 `[담당자 답변 필요]`, FR-054 참고 글 명시, FR-055 없는 글 금지 | `write_custom` + `ai/validators/interest_validator.py` |
| FR-076·078·080·082·084·203 격주 콘텐츠 (월요일 회차, 직전 2주 글, 최대 3편, 보낸 글 제외, 행사 후기는 그 행사 참석자만), FR-079·081 대상·중복, FR-085 전달 이력 | `write_regular` + `communications/service.py::generate_regular` |
| FR-036~043·046~051·194 관심사·추천 | `ai/agents/interest_agent.py` (ADR-B01) |

## 가상데이터 실행 결과 (2026-12-01, 규칙만)

| 항목 | 결과 |
|---|---|
| 관심사 분석 | 306건, 담당자 확인 필요 102건 (LLM 연결 시 감소 예상) |
| 감사 메일 | 준비 208 · 승인 불가 42 (E05 설문 링크 없음 → FR-198 확인용으로 비워 둠) |
| 맞춤 연락 | 질문 있는 참석자 148명 전원 초안 생성. 준비 52 · 담당자 답변 필요 106 · 제외 2 (질문 없는 미동의자) |
| 격주 콘텐츠 (10/5 회차) | 준비 212 · 제외 4 (맞는 글 없음). 대상 기간 9/21~10/4 발행 4편 |
| 영업 인계 후보 | 73건 (높음 32 · 보통 41) |
| 정책 검사 | 준비 상태 초안 472건 전부 통과 |

## 다른 담당과 맞출 것

- **A (참가자·행사)**: `b_view.py`가 A의 테이블(events·participants·event_participations·consent_records·survey_responses·historical_contacts·field_notes)을 읽습니다. 설문은 A가 참가자와 연결한 응답(45건 중 25건)만 씁니다. 행사 자료·설문 링크 컬럼이 비어 있어 `seed_b_demo.py`가 데모 링크를 채웁니다 (`data/fixtures/event_meta.json`, E05 설문은 FR-198 확인용으로 비움). 실제 링크는 A의 행사 등록(FR-016)에서 받아야 합니다.
- **C (승인·발송·영업 규칙)**: 초안의 `status`(ready/needs_answer/blocked/excluded)를 승인 큐가 이어받습니다. 영업 인계 판정은 `backend/app/rules/sales_rules.py`의 **임시 규칙**(`provisional-B`)이며, 기한(3영업일/7일)도 C 확정 전 값입니다.
- **확인 필요**: 기존 뉴스레터 구독자 명단(약 1,200명, FR-079·083)은 받지 못해 fixture 2건으로 대신했습니다. 영업팀장의 연락처 열람 범위(FR-191)는 인계 대상의 이메일까지 보여 주는 것으로 가정했습니다.
