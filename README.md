# ReAx

**AI-powered Event Follow-up Management Platform**

기업의 행사 운영 데이터를 통합하고, AI 기반 참가자 분석과 맞춤형 후속 연락, 승인 및 영업 인계 업무를 자동화하는 AX 솔루션입니다.

## 01. Project Overview

기존 행사 후속 관리 업무는 행사별로 분산된 참가자 데이터, 담당자의 수작업에 의존하는 후속 연락, 불명확한 영업 인계 기준으로 인해 업무 지연 및 누락이 발생하고 있습니다.

ReAx는 이러한 문제를 해결하기 위해 참가자 중심의 통합 데이터베이스를 구축하고, AI와 규칙 기반 업무 자동화를 결합하여 행사 이후의 고객 관리 프로세스를 개선합니다.

### AS-IS / TO-BE

| AS-IS | TO-BE |
|---|---|
| 행사별로 분산된 참가자 데이터 | 참가자 중심 통합 데이터베이스 |
| 담당자의 수작업 및 기억에 의존 | 데이터 기반 후속 업무 자동화 |
| 일괄적인 이메일 문안 | AI 기반 개인화 이메일 생성 |
| 관심사와 무관한 콘텐츠 전달 가능성 | 관심사 기반 콘텐츠 매칭 |
| 불명확한 영업 인계 기준 | 규칙 기반 영업 리드 판별 |
| 분산된 연락 및 승인 이력 | 통합 워크플로우 및 이력 관리 |
| 후속 관리 성과 측정의 어려움 | 데이터 기반 성과 대시보드 |

## 02. Project Goals

- 행사별로 분산된 데이터를 통합하여 참가자 중심의 데이터 관리 체계 구축
- AI 기반 참가자 관심사 및 영업 의도 분석
- 참가자별 관심사에 적합한 콘텐츠 추천 및 맞춤형 이메일 생성
- 수신 동의와 기업 업무 정책을 준수하는 후속 관리 자동화
- Human-in-the-loop 기반 이메일 검토 및 승인 프로세스 구축
- 영업 인계 대상 식별 및 업무 누락 방지
- 사용자 역할별 접근 권한 및 개인정보 보호 체계 구축

## 03. Key Features

### Data Integration
- Excel 및 CSV 기반 데이터 수집
- 행사별 데이터 형식 표준화
- 이메일 기반 동일인 식별
- 참가자, 행사, 설문 및 후속 연락 이력 통합
- 데이터 유효성 검사 및 예외 처리

### AI-powered Analysis
- 사전 질문 및 설문 기반 관심사 추출
- 참가자 맥락 기반 영업 의도 분석
- 관심사 및 질문 기반 콘텐츠 매칭
- 개인화 이메일 초안 생성
- 근거 기반 AI 응답 검증

### Workflow Automation
- 행사 종료 후 감사 메일 생성
- 참가자별 맞춤 연락 관리
- 정기 콘텐츠 전달
- 발송 일정 및 기한 관리
- 개별 및 일괄 승인
- 가상 이메일 발송 및 이력 관리

### Sales Lead Management
- 기업 정책 기반 영업 인계 대상 판별
- 영업 리드 우선순위 관리
- 참가자 통합 이력 전달
- 영업 연락 결과 및 문의 관리

### Security & Governance
- JWT 기반 사용자 인증
- RBAC 기반 역할별 권한 관리
- 리소스 단위 데이터 접근 제어
- 외부 AI 호출 전 개인정보 마스킹
- 수신 동의 기반 연락 정책 검증
- 담당자 승인 및 감사 로그 관리

## 04. System Architecture

ReAx는 Modular Monolith 아키텍처를 기반으로 데이터 처리, AI 분석, 비즈니스 정책 및 업무 실행 영역을 분리합니다.

### Core Engines

| Engine | Responsibility |
|---|---|
| AI Engine | 관심사 추출, 영업 의도 분석, 콘텐츠 매칭, 이메일 생성 |
| Rule Engine | 수신 동의, 연락 조건, 영업 인계 기준, 승인 정책 검증 |
| Workflow Engine | 업무 실행 순서, 일정, 상태 전환 및 재시도 관리 |

AI는 비정형 데이터의 의미를 분석하고 콘텐츠와 문안을 생성합니다. 확정적인 기업 업무 정책은 Rule Engine에서 검증하며, Workflow Engine이 전체 업무 실행을 제어합니다.

## 05. Data Pipeline

1. Raw Data — 기업 제공 원본 데이터 수집
2. Extraction — Excel 및 CSV 데이터 추출
3. Transformation — 컬럼 매핑 및 데이터 정규화
4. Validation — 데이터 형식 및 유효성 검증
5. Identity Resolution — 동일인 식별 및 참여 이력 통합
6. Loading — PostgreSQL 적재
7. AI Analysis — 관심사 및 영업 의도 분석
8. Workflow — 후속 연락, 승인 및 영업 인계

원본 데이터와 정규화된 데이터, AI 분석 결과를 분리하여 데이터 추적성과 정합성을 확보합니다.

## 06. Tech Stack

| Category | Technology |
|---|---|
| Frontend | Next.js, TypeScript |
| UI | Tailwind CSS, shadcn/ui |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| DB Driver | psycopg |
| Migration | Alembic |
| Data Processing | Pandas, OpenPyXL |
| Validation | Pydantic |
| AI | LLM API, Structured Output |
| AI Architecture | Task-specific Agents, Context Engineering |
| Workflow | APScheduler, State Machine |
| Authentication | JWT |
| Authorization | RBAC, Resource-level Access Control |
| Privacy | PII Masking, Privacy Gateway |
| Infrastructure | Docker Compose |
| Testing | Pytest, Playwright |
| CI/CD | GitHub Actions |

## 07. Project Structure

```
ReAx/
├── frontend/
├── backend/
│   ├── app/
│   │   ├── core/
│   │   ├── db/
│   │   ├── modules/
│   │   ├── ingestion/
│   │   ├── ai/
│   │   │   ├── agents/
│   │   │   ├── context/
│   │   │   ├── retrieval/
│   │   │   ├── prompts/
│   │   │   ├── schemas/
│   │   │   └── pipelines/
│   │   ├── rules/
│   │   ├── workflows/
│   │   ├── security/
│   │   ├── integrations/
│   │   └── main.py
│   ├── alembic/
│   └── tests/
├── data/
│   ├── raw/
│   ├── staging/
│   ├── processed/
│   ├── seeds/
│   ├── reference/
│   ├── fixtures/
│   └── uploads/
├── evaluation/
├── scripts/
├── docs/
├── infra/
├── .github/
├── .vscode/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

## 08. Database Design

PostgreSQL 기반 관계형 데이터베이스를 직접 구축하며, SQLAlchemy와 Alembic을 활용하여 데이터 모델과 스키마 변경 이력을 관리합니다.

주요 데이터 도메인은 다음과 같습니다.

| Domain | Description |
|---|---|
| Core | 사용자, 참가자, 행사 및 참여 이력 |
| Ingestion | 데이터 등록, 전처리 및 예외 처리 |
| Interaction | 설문, 수신 동의, 연락 이력 |
| AI & Content | 관심사 분석, 발행 콘텐츠 및 추천 결과 |
| Communication | 이메일 초안, 문안 버전, 승인 및 발송 |
| Sales | 영업 리드, 인계 근거 및 문의 |
| Operations | 자동화 작업 및 감사 로그 |

### 로컬 개발 DB 초기화

팀원이 각자의 PostgreSQL에서 같은 가상데이터로 개발을 시작할 수 있습니다. 쓰기 권한이 있는 개발 계정과 빈 PostgreSQL DB를 준비한 뒤, 저장소 루트에서 아래 명령을 실행합니다. 접속 주소의 예시 사용자·비밀번호·포트·DB 이름은 자신의 로컬 설정에 맞게 바꿉니다.

```bash
python -m pip install 'alembic==1.20.1' 'SQLAlchemy==2.1.9' 'psycopg[binary]==3.3.9' 'openpyxl>=3.1,<4'
export DATABASE_URL='postgresql+psycopg://reax:local_password@127.0.0.1:5432/reax_demo'
python scripts/seed_demo_data.py
```

스크립트는 Alembic 최신 리비전을 적용한 뒤 `data/raw/가상데이터/`의 행사 목록, E01~E06 명단, 만족도 설문, 과거 연락 기록을 적재합니다. 다른 위치에 원본을 두었다면 `--data-dir`로 지정할 수 있습니다.

빈 DB에서 행사 **6건**, 신청 **306건**, 참석 **250건**, 참가자 **283명**, 설문 **45건**, 과거 연락 **25건**이 생성됩니다. 같은 원본으로 재실행하면 명단은 기존 행을 갱신하고 설문과 과거 연락은 중복 건너뛰기로 집계합니다. 팀원마다 별도 로컬 DB를 쓰므로 개발 중에 기록한 메모나 승인 상태는 각자의 DB에 저장됩니다.

## 09. AI Governance

ReAx는 AI의 판단과 기업의 비즈니스 정책을 분리하는 하이브리드 구조를 적용합니다.

- **Human-in-the-loop:** 담당자의 최종 검토 및 승인
- **Grounding:** 제공된 데이터에 근거한 AI 응답
- **Privacy by Design:** 외부 AI 전달 데이터 최소화
- **Deterministic Rules:** 수신 동의, 접근 권한 및 승인 정책의 규칙 기반 검증
- **Traceability:** AI 판단 근거 및 업무 처리 이력 관리

## 10. Evaluation

AI 분석 성능과 시스템의 업무 정책 준수 여부를 검증합니다.

| Evaluation Area | Metric |
|---|---|
| Interest Extraction | Accuracy, Precision, Recall, F1-score |
| Sales Intent Classification | Precision, Recall, F1-score |
| Content Matching | Relevance, Precision@K |
| Email Generation | Personalization, Groundedness |
| Policy Compliance | 정책 위반 건수 |
| Access Control | 무단 접근 건수 |
| Workflow | 후속 연락 처리율, 기한 준수율, 업무 누락률 |

## 11. Development Roadmap

- [ ] 요구사항 및 비즈니스 정책 확정
- [ ] 시스템 아키텍처 설계
- [ ] ERD 및 데이터 딕셔너리 작성
- [ ] PostgreSQL 개발 환경 구축
- [ ] ETL Pipeline 구현
- [ ] 참가자 통합 DB 구축
- [ ] 인증 및 역할별 권한 관리
- [ ] 개인정보 보호 Gateway 구현
- [ ] Rule Engine 구현
- [ ] AI Agent 개발
- [ ] Workflow Engine 개발
- [ ] 프론트엔드 개발
- [ ] AI Evaluation 및 통합 테스트
- [ ] 시스템 시연 및 결과 보고

## 12. Project Scope

본 프로젝트는 기업의 행사 후속 관리 업무에 대한 AI 기반 자동화 가능성을 검증하고, MVP 수준의 통합 업무 시스템을 구축하는 것을 목표로 합니다.

기업에서 제공한 가상 데이터를 활용하며, 이메일은 실제 외부 발송 없이 초안 생성, 승인 및 가상 발송 형태로 구현합니다.

실제 개인정보 처리, 외부 시스템 연동 및 운영 환경 배포는 향후 확장 영역으로 고려합니다.

## 13. Security Notice

기업 제공 원본 데이터, 가공된 참가자 데이터, 환경 변수, API Key 및 DB 인증 정보는 GitHub 저장소에 직접 업로드하지 않습니다.

## 14. Project Status

🚧 Under Development

현재 요구사항 분석 및 시스템 설계를 진행하고 있으며, 기업 멘토링 결과에 따라 세부 업무 정책과 기술 설계가 변경될 수 있습니다.

---

**ReAx — AI-powered transformation of event follow-up workflows.**
