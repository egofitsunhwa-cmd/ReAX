# AGENTS.md — ReAx 작업 안내 (Codex 등 코딩 에이전트용)

행사 후속 관리 AX(ReAx) 저장소. 요구사항 정의서 기준 FR-001~214, NFR-001~032.
이 파일은 B 파트(김선화) 브랜치 `feature/ai-engine`에서 추가했다. 팀 전체 규칙이 정해지면 그에 맞춰 고친다.

## 저장소 규칙 (팀 공통)
- 브랜치: main(안정) · develop(통합) · feature/data-pipeline(A 적재) · feature/database(ERD·모델) · feature/ai-engine · feature/rule-engine · feature/workflow · feature/security · feature/frontend
- 백엔드 패키지 루트는 `backend/` (`from app....` import). AI 패키지는 저장소 최상위 `ai/` (`app.core.config` 를 import 하면 sys.path 에 잡힌다).
- DB는 PostgreSQL 전용 (`DATABASE_URL`, psycopg). 스키마 변경은 반드시 Alembic 마이그레이션(`backend/alembic/versions/000N_*.py`)으로 한다. A의 테이블은 `app/db/schema.py`(Core Table), B의 테이블은 ORM 이지만 같은 `metadata` 를 쓴다.
- 팀 metadata 의 naming convention 에 인덱스(ix) 규칙이 없으므로 `index=True` 대신 이름 있는 `Index("ix_<table>_<col>", ...)` 를 쓴다 (autogenerate 오류 방지).
- 가상데이터는 `data/raw/가상데이터/`. 실제 개인정보를 커밋하지 않는다 (data/raw·staging·processed 는 gitignore).
- 외부로 실제 메일을 보내지 않는다 (NFR-013, 가상 발송만).

## 로컬 실행
```bash
python -m pip install 'alembic==1.20.1' 'SQLAlchemy==2.1.9' 'psycopg[binary]==3.3.9' 'openpyxl>=3.1,<4'
python -m pip install -r backend/requirements-b.txt
export DATABASE_URL='postgresql+psycopg://reax:local_password@127.0.0.1:5432/reax_demo'
python scripts/seed_demo_data.py      # A: 0001~0003 + 데모 데이터
python scripts/seed_b_demo.py         # B: 0004~ + 관심사·초안·영업 인계 (alembic upgrade head 까지 적용)
# 로그인: DB 가 이 컴퓨터(localhost)면 서버가 뜰 때 로그인 비밀키와 데모 계정(head.kim · ops.lee · sales.park / demo-pass-1234)을 자동으로 만든다.
#   원격·공유 DB 에서는 자동으로 만들지 않으므로 REAX_AUTH_SECRET(16자 이상)을 설정하고 python scripts/seed_users.py 를 실행한다. (REAX_DEV_BOOTSTRAP=0 으로 자동 준비 끄기)
cd backend && uvicorn app.main:app --reload
# 프론트: cd frontend && REAX_API_URL=http://127.0.0.1:8000 npm run dev → http://localhost:3000 (127.0.0.1 로 열면 일부 동작이 막힘)
export TEST_DATABASE_URL='postgresql+psycopg://reax:local_password@127.0.0.1:5432/reax_test'
python -m pytest ai/tests backend/tests -q   # 47개, 변경 후 반드시 통과시킨다
```

## B 파트 범위와 위치
담당: 관심사 분석(Q-01, FR-036~043), 발행 글 등록·검색·추천(FR-044~056·194), 감사·맞춤·격주 문안(FR-057~085 문안 항목·199·200·203),
글쓰기 기준(FR-086~095), 미리보기·수정·재생성(FR-096~098), 답변 모음(FR-195~197), 영업 인계 목록·결과 입력(FR-139~144·212·214).

| 하는 일 | 파일 |
|---|---|
| 관심사 에이전트 (규칙 → 확인 캐시 → LLM, 검증기) | `ai/agents/interest_agent.py`, `ai/agents/rule_extractor.py`, `ai/validators/interest_validator.py`, `ai/prompts/interest_extraction_v1.md` |
| 참가자 누적 프로필 (질문·설문·참석 이력 집계, 근거 검증) | `ai/agents/profile_builder.py`, `ai/validators/profile_validator.py`, `ai/schemas/profile.py`, 테이블 `interest_profiles` (0005), 변경분만 재분석·LLM 캐시 (0006), 업로드 후 자동 분석 `content/service.py: auto_analyze` |
| 글 추천 | `ai/retrieval/content_matcher.py` |
| 문안 작성 (토큰 상태 저장, 미리보기에서만 개인정보 결합) | `ai/agents/draft_writer.py` |
| 글쓰기 기준 검사 | `ai/validators/writing_policy.py` + `data/reference/writing_policy.json` |
| 분류 기준·직함 사전 | `data/reference/interest_taxonomy.json`, `data/reference/job_title_map.json` |
| A 테이블 읽기 (B는 쓰기 금지) | `backend/app/modules/participants/b_view.py` |
| API | `backend/app/modules/{content,communications,sales}/router.py`, 문서 `docs/api/b-part-api.md` |
| 영업 인계 판정 (임시, C와 합의 전) | `backend/app/rules/sales_rules.py` |
| 설계 근거·평가 | `docs/decisions/ADR-B01-interest-agent.md`, `evaluation/` |

## C 파트(한지원) 영업 인계 위치 — feature/sales-lead
노션 요구사항 담당자 기준: FR-126~138·141·143~147·214 + 매니저 판단으로 넘기기(요구사항 밖 추가).
| 하는 일 | 파일 |
|---|---|
| 영업 인계 판정 (확정 규칙, 1~5순위·바로 인계/영업 후보) | `backend/app/rules/lead_rules.py` + `data/reference/sales_lead_rules.json` (B 임시 규칙 `sales_rules.py` 는 더 이상 쓰지 않음) |
| 영업 후보·맡기·매니저 판단 넘기기·자동 인계·인계 누락 | `backend/app/modules/sales/leads.py`, `leads_router.py` |
| 영업 상태 규칙 (상태 이력·종료 이유·보류 날짜·문의 자동 기록) | `backend/app/modules/sales/status_rules.py`, `c_models.py`, 마이그레이션 `0010` |
| 문의 실적 집계·행사 귀속 | `backend/app/modules/reporting/inquiries.py`, `router.py` |
| API 문서 | `docs/api/c-sales-lead-api.md` |

## 지켜야 할 것
- 초안 본문에는 `{{호칭}}` `{{발신자}}` 토큰만 두고 이름·이메일·회사명을 넣지 않는다 (NFR-004·006). LLM에도 보내지 않는다.
- 추천 글은 분류 체계 안 주제 + 발송 기준일 이전 글만, 메일 한 통에 한 편. 근거가 없으면 `[담당자 답변 필요]` 로 두고 `needs_answer` 상태.
- 문안 규칙을 바꿀 때는 코드보다 `data/reference/*.json` 을 먼저 고친다.
- **담당자 확인·답변이 필요한 경우는 조용히 넘기거나 자동 확정하지 않는다.** 결과를 지우지 말고 사유와 함께 `담당자 답변 필요`/`needs_review` 항목으로 남겨 목록에서 조회되게 한다 (상태값만 바꾸지 말고 `needs_review`도 함께 켠다). LLM 실패로 이전 결과를 유지할 때도 '재분석 필요'로 표시하고, 담당자가 수정·승인하면 그때 내린다.
- 영업 결과 입력은 영업팀장(`X-Role: sales`)만. 권한은 서버에서 검증한다.

## 남은 일 (다음 작업 후보)
1. `ANTHROPIC_API_KEY` 로 에이전트 경로 평가 (`python -m evaluation.evaluators.eval_interest`, unseen 목표 80%+)
2. C(feature/rule-engine·workflow)와 초안 상태(ready/needs_answer/blocked/excluded) → 승인 큐 연결, 영업 판정 규칙 교체
3. 화면(feature/frontend): H-06 관심사·콘텐츠, H-07 메일 초안, H-10/S-10 영업 인계, M-10 결과 입력 (Figma 시안 기준)
4. 기존 뉴스레터 구독자 명단(FR-079) 테이블과 적재 — 현재는 fixture 2건
