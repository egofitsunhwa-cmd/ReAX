"""C 파트 ORM 모델을 한 번에 불러와 metadata 에 등록한다 (Alembic env.py·테스트에서 import)."""
from app.workflows import models as workflow_models  # noqa: F401
