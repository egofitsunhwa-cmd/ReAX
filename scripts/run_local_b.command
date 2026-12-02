#!/bin/bash
# ReAx B 파트 로컬 실행 (macOS). Finder 에서 더블클릭하거나 터미널에서 ./scripts/run_local_b.command
#  - Python 3.11+ / PostgreSQL 16 이 없으면 Homebrew 로 설치
#  - 로컬 DB reax_demo 생성 → 팀 데모 데이터(scripts/seed_demo_data.py) → B 데모(scripts/seed_b_demo.py)
#  - 로그인 계정(head.kim·ops.lee·sales.park)과 로그인 비밀키를 만들고 API 서버 실행 (종료: 이 창에서 Ctrl+C)
set -e
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
PORT="${PORT:-8000}"
DB_NAME="${DB_NAME:-reax_demo}"
LOG="$ROOT/data/staging/run_local_b.log"
mkdir -p "$ROOT/data/staging"
say() { printf "\n\033[1;32m▶ %s\033[0m\n" "$1"; }
fail() { printf "\n\033[1;31m✖ %s\033[0m\n" "$1"; read -n 1 -s -r -p "아무 키나 누르면 창을 닫습니다"; exit 1; }

# Homebrew
if [ -x /opt/homebrew/bin/brew ]; then eval "$(/opt/homebrew/bin/brew shellenv)"; elif [ -x /usr/local/bin/brew ]; then eval "$(/usr/local/bin/brew shellenv)"; fi
command -v brew >/dev/null || fail "Homebrew 가 없습니다. https://brew.sh 안내대로 설치한 뒤 다시 실행하세요."

say "1/6 Python 3.11+ 확인"
PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v $c >/dev/null && $c -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)'; then PY=$(command -v $c); break; fi
done
if [ -z "$PY" ]; then say "Python 3.12 설치 (brew install python@3.12)"; brew install python@3.12; PY="$(brew --prefix python@3.12)/bin/python3.12"; fi
echo "사용: $PY ($($PY --version))"
[ -d .venv ] || $PY -m venv .venv
source .venv/bin/activate
python -m pip install -q --upgrade pip
python -m pip install -q 'alembic==1.20.1' 'SQLAlchemy==2.1.9' 'psycopg[binary]==3.3.9' 'openpyxl>=3.1,<4'
python -m pip install -q -r backend/requirements.txt -r backend/requirements-b.txt

say "2/6 PostgreSQL 확인"
if ! pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1; then
  if ! brew list postgresql@16 >/dev/null 2>&1; then say "PostgreSQL 16 설치 (brew install postgresql@16)"; brew install postgresql@16; fi
  brew services start postgresql@16
  export PATH="$(brew --prefix postgresql@16)/bin:$PATH"
  for i in $(seq 1 20); do pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1 && break; sleep 1; done
fi
command -v psql >/dev/null || export PATH="$(brew --prefix postgresql@16)/bin:$PATH"
pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1 || fail "PostgreSQL(127.0.0.1:5432)에 연결할 수 없습니다."

DB_USER="${DB_USER:-$(whoami)}"
export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://${DB_USER}@127.0.0.1:5432/${DB_NAME}}"
if ! psql -h 127.0.0.1 -U "$DB_USER" -d postgres -Atc "select 1" >/dev/null 2>&1; then
  fail "PostgreSQL 사용자 '$DB_USER' 로 접속할 수 없습니다. 이미 쓰는 계정이 있으면 DATABASE_URL 을 지정해 다시 실행하세요.
예) DATABASE_URL='postgresql+psycopg://reax:비밀번호@127.0.0.1:5432/reax_demo' ./scripts/run_local_b.command"
fi
psql -h 127.0.0.1 -U "$DB_USER" -d postgres -Atc "select 1 from pg_database where datname='$DB_NAME'" | grep -q 1 || createdb -h 127.0.0.1 -U "$DB_USER" "$DB_NAME"
echo "DB: $DATABASE_URL"

say "3/6 팀 데모 데이터 적재 (scripts/seed_demo_data.py)"
python scripts/seed_demo_data.py > "$LOG" 2> "$LOG.err" || { cat "$LOG.err"; fail "seed_demo_data.py 실패 (로그: $LOG)"; }
python - <<'PYEOF'
import json; d=json.load(open("data/staging/run_local_b.log"))
print("신청", sum(e["applications"] for e in d["events"]), "· 참석", sum(e["attended"] for e in d["events"]), "· 설문", d["surveys"], "· 과거 연락", d["contacts"])
PYEOF

say "4/6 B 데모 생성 (scripts/seed_b_demo.py)"
python scripts/seed_b_demo.py > "$LOG" 2> "$LOG.err" || { cat "$LOG.err"; fail "seed_b_demo.py 실패 (로그: $LOG)"; }
python - <<'PYEOF'
import json; d=json.load(open("data/staging/run_local_b.log"))
print("관심사", d["관심사 분석"]); print("영업 인계", d["영업 인계"]); print("초안", d["초안 상태"])
PYEOF

say "5/6 로그인 계정 만들기 (scripts/seed_users.py)"
# 로그인 비밀키(REAX_AUTH_SECRET)가 없으면 서버가 로그인을 열지 않는다(503). 이 컴퓨터에서만 쓰는 키를 한 번 만들어 둔다 (data/staging 은 git 에 올라가지 않음)
AUTH_FILE="$ROOT/data/staging/.reax_auth_secret"
[ -s "$AUTH_FILE" ] || python -c "import secrets; print(secrets.token_urlsafe(32))" > "$AUTH_FILE"
export REAX_AUTH_SECRET="$(cat "$AUTH_FILE")"
DEMO_PW="${REAX_DEMO_PASSWORD:-demo-pass-1234}"
python scripts/seed_users.py --password "$DEMO_PW" || fail "seed_users.py 실패"

say "API 서버 실행 → http://127.0.0.1:${PORT}/docs"
cat <<TXT
  화면(프론트)에서 로그인: 아이디 head.kim(본부장) · ops.lee(운영 매니저) · sales.park(영업팀장), 비밀번호 ${DEMO_PW}
    프론트: cd frontend && REAX_API_URL=http://127.0.0.1:${PORT} npm run dev  → http://localhost:3000
  Swagger(/docs)는 [Authorize] 에 로그인 토큰(POST /api/auth/login 응답의 token)을 넣어 호출합니다.
    개발용으로 X-Role 헤더를 쓰려면 REAX_ALLOW_ROLE_HEADER=1 로 서버를 띄웁니다.
  먼저 해 볼 것:
    GET  /api/sales/handoffs                       (X-Role: sales)  영업 인계 목록
    GET  /api/drafts?kind=custom&status=ready      (X-Role: ops)    맞춤 연락 초안
    GET  /api/drafts/{id}/preview                  (X-Role: ops)    실제 메일 미리보기
  종료: 이 창에서 Ctrl+C
TXT
(sleep 3; open "http://127.0.0.1:${PORT}/docs") &
cd backend && exec uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
