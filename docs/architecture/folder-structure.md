# 폴더 구조 설명

ReAx 저장소의 최상위 폴더와 하위 폴더의 역할을 정리한 문서입니다.
구조가 바뀌면 이 문서도 함께 갱신합니다.

## 전체 구조

```
ReAx/
├── frontend/                       # 프론트엔드
│   ├── src/
│   └── public/
│
├── backend/                        # 백엔드 (FastAPI)
│   ├── app/
│   │   ├── core/                   # 공통 환경 설정
│   │   ├── db/                     # PostgreSQL 연결 및 세션 관리
│   │   ├── modules/                # 업무 도메인별 기능
│   │   │   ├── events/             # 행사 등록 및 출석 상태
│   │   │   ├── participants/       # 동일인 식별, 참석 이력, 수신 동의
│   │   │   ├── communications/     # 발송 대상, 문안, 승인, 발송 이력
│   │   │   ├── content/            # 발행 글 목록 및 추천 결과 관리
│   │   │   ├── surveys/            # 설문 응답 및 참가자 매칭 결과
│   │   │   ├── interactions/       # 담당자 메모 및 후속 연락 이력
│   │   │   ├── sales/              # 영업 인계 및 처리 결과
│   │   │   └── reporting/          # 행사별 처리 현황 및 성과 집계
│   │   ├── ingestion/              # 엑셀 파싱, 매핑, 표준화, 검증
│   │   ├── rules/                  # 수신 동의, 발송, 영업 인계 정책
│   │   ├── workflows/              # 업무 실행, 예약, 승인, 재시도
│   │   ├── security/               # 인증, 권한 분기, 개인정보 보호
│   │   └── integrations/           # 이메일, 저장소 등 외부 서비스 연동
│   ├── alembic/                    # DB 스키마 및 마이그레이션
│   └── tests/                      # 기능 및 보안 테스트
│
├── ai/                             # 독립 AI Package
│   ├── agents/                     # 관심사 추출, 의도 분석, 문안 생성
│   ├── context/                    # AI 입력 맥락 구성
│   ├── retrieval/                  # 콘텐츠 검색 및 의미적 매칭
│   ├── prompts/                    # 프롬프트 및 버전 관리
│   ├── schemas/                    # AI 입출력 데이터 규격
│   ├── pipelines/                  # AI 분석 및 생성 프로세스
│   ├── validators/                 # AI 결과 및 근거 검증
│   ├── clients/                    # 외부 LLM API 연결
│   └── tests/                      # AI 모듈 단위 테스트
│
├── data/                           # 데이터 관리
│   ├── raw/                        # 기업 제공 원본 데이터
│   ├── templates/                  # 신규 행사 표준 엑셀 템플릿
│   ├── staging/                    # 전처리 중간 데이터
│   ├── processed/                  # 가공 및 통합된 참가자 데이터
│   ├── seeds/                      # 초기 DB 적재 데이터 및 설정
│   ├── reference/                  # 업무 정책 및 참고 자료
│   ├── fixtures/                   # 테스트용 가상 데이터
│   └── uploads/                    # 신규 업로드 데이터
│
├── evaluation/                     # AI 성능 평가
│   ├── datasets/                   # 평가용 데이터셋
│   ├── evaluators/                 # 평가 로직
│   └── reports/                    # 평가 결과
│
├── scripts/                        # 초기화 및 데이터 적재 스크립트
│
├── docs/                           # 프로젝트 산출물
│   ├── requirements/               # 요구사항 정의서
│   ├── architecture/               # 시스템 아키텍처
│   ├── database/                   # ERD 및 테이블 명세서
│   ├── api/                        # API 명세서
│   ├── security/                   # 보안 및 권한 정책
│   └── decisions/                  # 기술 선정 및 설계 근거
│
├── infra/                          # 인프라 및 배포 설정
├── .github/                        # CI/CD 및 협업 설정
└── .vscode/                        # 공통 개발 환경
```

## 설계 원칙

- **Modular Monolith:** 백엔드는 하나의 애플리케이션으로 배포하되, `modules/`의 업무 도메인별로 코드를 분리합니다.
- **AI와 정책의 분리:** 비정형 데이터의 해석과 문안 생성은 `ai/`가 맡고, 수신 동의·발송·영업 인계 같은 확정적 정책은 `backend/app/rules/`가 검증합니다. 업무 실행 순서와 상태 전환은 `backend/app/workflows/`가 제어합니다.
- **독립 AI Package:** `ai/`는 백엔드와 분리된 패키지로 두어 단위 테스트와 성능 평가(`evaluation/`)를 독립적으로 수행합니다.
- **데이터 단계 분리:** 원본(`raw`) → 전처리 중간(`staging`) → 가공 완료(`processed`)를 분리해 추적성과 정합성을 확보합니다.

## 폴더별 상세

### frontend/
Next.js와 TypeScript 기반 화면 코드입니다. `src/`에 소스를, `public/`에 정적 파일을 둡니다.

### backend/
FastAPI 기반 서버입니다.

| 경로 | 역할 |
|---|---|
| `app/core/` | 환경 설정 등 공통 설정 |
| `app/db/` | PostgreSQL 연결과 세션 관리 |
| `app/modules/` | 행사, 참가자, 발송, 콘텐츠, 설문, 연락 이력, 영업, 리포트 등 업무 도메인별 기능 |
| `app/ingestion/` | 엑셀·CSV 파싱, 컬럼 매핑, 표준화, 유효성 검증 |
| `app/rules/` | Rule Engine. 수신 동의, 발송 조건, 영업 인계 기준 |
| `app/workflows/` | Workflow Engine. 실행 순서, 예약, 승인, 재시도 |
| `app/security/` | JWT 인증, RBAC 권한 분기, 개인정보 마스킹 |
| `app/integrations/` | 이메일, 저장소 등 외부 서비스 연동 |
| `alembic/` | DB 스키마 변경 이력 |
| `tests/` | 기능 및 보안 테스트 |

### ai/
AI Engine 영역입니다.

| 경로 | 역할 |
|---|---|
| `agents/` | 관심사 추출, 영업 의도 분석, 문안 생성 등 작업별 Agent |
| `context/` | AI에 전달할 입력 맥락 구성 |
| `retrieval/` | 콘텐츠 검색 및 의미적 매칭 |
| `prompts/` | 프롬프트와 버전 관리 |
| `schemas/` | 입출력 데이터 규격(Structured Output) |
| `pipelines/` | 분석·생성 프로세스 |
| `validators/` | AI 결과와 근거 검증(Grounding) |
| `clients/` | 외부 LLM API 연결 |
| `tests/` | AI 모듈 단위 테스트 |

### data/
| 경로 | 역할 |
|---|---|
| `raw/` | 기업 제공 원본 데이터 |
| `templates/` | 신규 행사용 표준 엑셀 템플릿 |
| `staging/` | 전처리 중간 데이터 |
| `processed/` | 가공 및 통합된 참가자 데이터 |
| `seeds/` | 초기 DB 적재 데이터와 설정 |
| `reference/` | 업무 정책 및 참고 자료 |
| `fixtures/` | 테스트용 가상 데이터 |
| `uploads/` | 신규 업로드 데이터 |

> **주의:** 기업 제공 원본 데이터와 가공된 참가자 데이터는 GitHub에 올리지 않습니다. `raw/`, `staging/`, `processed/`, `uploads/` 등 개인정보가 포함될 수 있는 폴더는 `.gitignore`로 제외해야 합니다.

### evaluation/
AI 성능 평가 영역입니다. `datasets/`에 평가용 데이터셋, `evaluators/`에 평가 로직, `reports/`에 결과를 둡니다.

### scripts/
초기화 및 데이터 적재 스크립트를 둡니다.

### docs/
| 경로 | 역할 |
|---|---|
| `requirements/` | 요구사항 정의서 |
| `architecture/` | 시스템 아키텍처 (이 문서 포함) |
| `database/` | ERD 및 테이블 명세서 |
| `api/` | API 명세서 |
| `security/` | 보안 및 권한 정책 |
| `decisions/` | 기술 선정 및 설계 근거 |

### 기타
- `infra/`: 인프라 및 배포 설정 (Docker Compose 등)
- `.github/`: CI/CD(GitHub Actions) 및 협업 설정
- `.vscode/`: 팀 공통 개발 환경 설정
