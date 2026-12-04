# ReAx 배포 안내 (Render, 팀원용)

## 구성
- 웹 서비스 1개: `Dockerfile` 하나에 화면(Next.js)과 백엔드(FastAPI). 외부에는 화면만 열린다.
- PostgreSQL 1개: 외부 접속 차단.
- 설정 파일: `render.yaml` (Singapore, 웹 Starter 512MB + DB Basic 256MB).

## 처음 한 번
1. https://render.com 에 가입하고 GitHub 계정을 연결한 뒤 결제 수단을 등록한다.
2. Dashboard → New → Blueprint → 이 저장소 선택 → 브랜치 `main`.
3. 값을 입력한다.
   - `REAX_DEMO_PASSWORD`: 팀 계정 비밀번호 (12자 이상, 새로 정한다)
   - `OPENAI_API_KEY`: 선택. 비우면 저장된 AI 답과 규칙으로 동작한다. 넣는다면 사용 한도를 먼저 정한다.
4. Apply. 첫 시작 때 테이블을 만들고 가상 데모 데이터와 계정을 넣는다.
5. 배포 주소에서 `head.kim` · `ops.lee` · `sales.park` 로 로그인해 확인한다.

## 다시 배포
`main` 에 병합하면 자동으로 다시 배포된다. 테이블 변경(Alembic)은 시작할 때 적용되고, 데모 데이터는 계정이 이미 있으면 다시 넣지 않는다.

## 설정값
| 이름 | 설명 |
|---|---|
| `DATABASE_URL` | Render 가 넣는다 |
| `REAX_AUTH_SECRET` | Render 가 만든다 |
| `REAX_AS_OF` | 시연 기준일 (`2026-10-01`). 지우면 실제 오늘 |
| `REAX_DEMO_PASSWORD` | 처음 데이터를 넣을 때만 쓴다. 이후에 바꿔도 비밀번호는 바뀌지 않는다 |
| `OPENAI_API_KEY` | 선택 |

비밀번호를 바꾸려면 Render Shell 에서 `python scripts/seed_users.py --reset --password '...'` 를 실행한다
(`DATABASE_URL` 은 `postgresql+psycopg://` 로 시작해야 한다).

## 알아둘 것
- 서버는 1개만 둔다. 예약 발송·승인 지연 알림이 서버 안에서 돈다.
- 메일은 가상 발송만 한다 (NFR-013).
- 주소는 인터넷에 공개되고 접근 제한은 앱 로그인이다. 실제 개인정보는 넣지 않는다.
- 영업팀장의 참가자 조회 범위 제한(FR-175)은 아직 없다. 로그인한 영업팀장도 전체 참가자를 조회할 수 있다.

## 개발할 때
로컬 개발 방법은 그대로다. 배포 DB 는 직접 고치지 않는다.
