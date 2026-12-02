"""B 파트 ORM 모델을 한 번에 불러와 metadata 에 등록한다 (Alembic env.py·테스트에서 import)."""
from app.modules.communications import models as communications_models  # noqa: F401
from app.modules.content import models as content_models  # noqa: F401
from app.modules.sales import models as sales_models  # noqa: F401
from app.modules.sales import c_models as sales_c_models  # noqa: F401  (C: 상태 이력·문의 실적)
