import os

from alembic import context
from app.db.schema import metadata
import app.db.b_models  # noqa: F401,E402  B 파트 ORM 테이블(관심사·초안·영업)을 같은 metadata 에 등록
import app.db.c_models  # noqa: F401,E402  C 파트 ORM 테이블(승인 요청·승인 기록)을 같은 metadata 에 등록
from sqlalchemy import create_engine, pool

database_url = os.environ.get("DATABASE_URL")
if not database_url:
    raise RuntimeError("DATABASE_URL must point to a PostgreSQL database.")

if context.is_offline_mode():
    context.configure(url=database_url, target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
