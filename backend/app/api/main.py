from fastapi import APIRouter

from app.api.routes import items, login, private, users, utils
from app.core.config import settings
from app.modules.catalog.router import router as catalog_router
from app.modules.customers.router import router as customers_router
from app.modules.feedback.router import router as feedback_router
from app.modules.files.router import router as files_router
from app.modules.finance.router import router as finance_router
from app.modules.inventory.router import router as inventory_router
from app.modules.laboratory.router import router as laboratory_router
from app.modules.matters.router import router as matters_router
from app.modules.organization.personnel import router as personnel_router
from app.modules.organization.router import router as organization_router
from app.modules.production.router import router as production_router
from app.modules.sales.router import router as sales_router
from app.modules.service_records.router import router as services_router
from app.modules.shipping.dispatch import router as dispatch_router
from app.modules.shipping.logistics import router as logistics_router
from app.modules.shipping.router import router as shipping_router
from app.modules.workbench.router import router as workbench_router

api_router = APIRouter()
api_router.include_router(production_router)
api_router.include_router(inventory_router)
api_router.include_router(catalog_router)
api_router.include_router(sales_router)
api_router.include_router(files_router)
api_router.include_router(organization_router)
api_router.include_router(customers_router)
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(items.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)

api_router.include_router(shipping_router)

api_router.include_router(logistics_router)
api_router.include_router(dispatch_router)

api_router.include_router(finance_router)

api_router.include_router(services_router)

api_router.include_router(feedback_router)

api_router.include_router(laboratory_router)

api_router.include_router(matters_router)

api_router.include_router(workbench_router)

api_router.include_router(personnel_router)
