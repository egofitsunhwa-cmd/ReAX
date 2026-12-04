#!/usr/bin/env bash
# 배포 서버 시작: DB 준비 → (처음 한 번) 데모 데이터와 계정 → 백엔드 + 화면.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${DATABASE_URL:?DATABASE_URL 이 필요합니다}"
: "${REAX_AUTH_SECRET:?REAX_AUTH_SECRET(16자 이상)이 필요합니다}"
: "${PORT:=3000}"
BACKEND_PORT="${REAX_BACKEND_PORT:-8000}"
if [ "${#REAX_AUTH_SECRET}" -lt 16 ]; then echo "REAX_AUTH_SECRET 은 16자 이상이어야 합니다" >&2; exit 1; fi
if [ "$PORT" = "$BACKEND_PORT" ]; then echo "PORT 는 $BACKEND_PORT 을 쓸 수 없습니다 (백엔드가 사용)" >&2; exit 1; fi

# 호스팅 서비스는 postgres:// 또는 postgresql:// 로 준다. 우리 드라이버(psycopg) 형식으로 바꾼다.
case "$DATABASE_URL" in
  postgres://*)   DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgres://}" ;;
  postgresql://*) DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgresql://}" ;;
esac
export DATABASE_URL

(cd backend && python -m alembic upgrade head)

# 계정이 하나도 없을 때만 처음 데이터를 넣는다. 계정을 마지막에 만들므로 중간에 실패하면 다음 시작 때 다시 시도한다.
has_users=$(cd backend && python -c 'import os
from sqlalchemy import create_engine, text
with create_engine(os.environ["DATABASE_URL"]).connect() as c:
    print(c.execute(text("select exists(select 1 from user_accounts)")).scalar())')
if [ "$has_users" = "False" ]; then
  : "${REAX_DEMO_PASSWORD:?처음 시작에는 REAX_DEMO_PASSWORD(팀 계정 비밀번호, 12자 이상)가 필요합니다}"
  if [ "${#REAX_DEMO_PASSWORD}" -lt 12 ] || [ "$REAX_DEMO_PASSWORD" = "demo-pass-1234" ]; then
    echo "REAX_DEMO_PASSWORD 는 12자 이상이어야 하고 공개된 기본값은 쓸 수 없습니다" >&2; exit 1
  fi
  echo "처음 시작: 데모 데이터를 넣습니다"
  python scripts/seed_demo_data.py >/dev/null
  python scripts/seed_b_demo.py >/dev/null
  python scripts/seed_users.py --password "$REAX_DEMO_PASSWORD" >/dev/null   # 비밀번호가 로그에 남지 않게 출력은 버린다
  echo "데모 데이터와 계정(head.kim · ops.lee · sales.park)을 만들었습니다"
fi

(cd backend && exec python -m uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT") &
api=$!
# 백엔드가 응답한 뒤에 화면을 연다 (화면이 먼저 뜨면 상태 확인은 통과해도 로그인이 실패한다).
until python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:$BACKEND_PORT/health',timeout=2)" 2>/dev/null; do
  kill -0 "$api" 2>/dev/null || { echo "백엔드가 시작하지 못했습니다" >&2; exit 1; }
  sleep 1
done
(cd frontend && REAX_API_URL="http://127.0.0.1:$BACKEND_PORT" exec node node_modules/next/dist/bin/next start -H 0.0.0.0 -p "$PORT") &
web=$!
trap 'kill "$api" "$web" 2>/dev/null || true; wait || true; exit 0' TERM INT
# 둘 중 하나라도 죽으면 컨테이너를 끝내 호스팅 서비스가 다시 시작하게 한다.
while kill -0 "$api" 2>/dev/null && kill -0 "$web" 2>/dev/null; do sleep 5 & wait $! || true; done
kill "$api" "$web" 2>/dev/null || true
exit 1
