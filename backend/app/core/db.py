from sqlmodel import Session, create_engine, select

from app import crud
from app.core.config import settings
from app.models import User, UserCreate
from app.modules.audit import models as audit_models  # noqa: F401
from app.modules.catalog import models as catalog_models  # noqa: F401
from app.modules.customers import models as customer_models  # noqa: F401
from app.modules.feedback import models as feedback_models  # noqa: F401
from app.modules.files import models as file_models  # noqa: F401
from app.modules.finance import models as finance_models  # noqa: F401
from app.modules.inventory import models as inventory_models  # noqa: F401
from app.modules.laboratory import models as laboratory_models  # noqa: F401
from app.modules.matters import models as matters_models  # noqa: F401
from app.modules.organization import models as organization_models  # noqa: F401
from app.modules.production import models as production_models  # noqa: F401
from app.modules.sales import models as sales_models  # noqa: F401
from app.modules.service_records import models as service_models  # noqa: F401
from app.modules.shipping import dispatch_models, logistics_models  # noqa: F401
from app.modules.shipping import models as shipping_models  # noqa: F401

engine = create_engine(str(settings.DATABASE_URL), pool_pre_ping=True)


# make sure all SQLModel models are imported (app.models) before initializing DB
# otherwise, SQLModel might fail to initialize relationships properly
# for more details: https://github.com/fastapi/full-stack-fastapi-template/issues/28


def init_db(session: Session) -> None:
    # Tables should be created with Alembic migrations
    # But if you don't want to use migrations, create
    # the tables un-commenting the next lines
    # from sqlmodel import SQLModel

    # This works because the models are already imported and registered from app.models
    # SQLModel.metadata.create_all(engine)

    user = session.exec(
        select(User).where(User.email == settings.FIRST_SUPERUSER)
    ).first()
    if not user:
        user_in = UserCreate(
            email=settings.FIRST_SUPERUSER,
            password=settings.FIRST_SUPERUSER_PASSWORD,
            is_superuser=True,
        )
        user = crud.create_user(session=session, user_create=user_in)
