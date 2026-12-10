import uuid
from collections.abc import Sequence
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.catalog.models import CatalogItem
from app.modules.customers.models import Customer
from app.modules.organization.models import Employee
from app.modules.organization.policy import require
from app.modules.organization.read_context import read_context
from app.modules.sales.models import OrderAction, SalesOrder
from app.modules.service_records import service
from app.modules.service_records.models import (
    ServiceCreate,
    ServiceProduct,
    ServiceRecord,
    ServiceSupplement,
    ServiceUpdate,
    SupplementCreate,
)
from app.modules.service_records.policy import (
    customer_scope,
    service_access,
    service_filter,
)

router = APIRouter(prefix="/service-records", tags=["services"])


class ProductView(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    specification: str


class SupplementView(BaseModel):
    id: uuid.UUID
    reason: str
    content: str
    created_at: datetime
    author_name: str


class ServiceView(BaseModel):
    id: uuid.UUID
    code: str
    customer_id: uuid.UUID
    customer_code: str
    customer_name: str
    sales_employee_id: uuid.UUID
    sales_name: str
    technical_employee_id: uuid.UUID
    technical_name: str
    responsible_technical_name: str
    responsible_technical_id: uuid.UUID
    current_sales_id: uuid.UUID
    current_sales_name: str
    current_technical_id: uuid.UUID
    current_technical_name: str
    service_date: date
    mode: str
    location: str
    order_id: uuid.UUID | None
    purpose: str
    content: str
    customer_feedback: str
    result: str
    follow_up: str
    status: str
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    version: int
    products: list[ProductView]
    supplements: list[SupplementView]


class ServicePage(BaseModel):
    data: list[ServiceView]
    count: int


class CustomerOption(BaseModel):
    id: uuid.UUID
    code: str
    name: str


class OrderOption(BaseModel):
    id: uuid.UUID
    code: str


class ServiceOptions(BaseModel):
    customers: list[CustomerOption]
    products: list[CustomerOption]
    orders: list[OrderOption]


def name(session: SessionDep, employee_id: uuid.UUID) -> str:
    employee = session.get(Employee, employee_id)
    return employee.name if employee else "历史员工"


def service_views(
    session: SessionDep, rows: Sequence[ServiceRecord]
) -> list[ServiceView]:
    if not rows:
        return []
    ids = [r.id for r in rows]
    customers = {
        c.id: c
        for c in session.exec(
            select(Customer).where(col(Customer.id).in_({r.customer_id for r in rows}))
        ).all()
    }
    products = session.exec(
        select(ServiceProduct).where(col(ServiceProduct.service_id).in_(ids))
    ).all()
    supplements = session.exec(
        select(ServiceSupplement)
        .where(col(ServiceSupplement.service_id).in_(ids))
        .order_by(col(ServiceSupplement.created_at))
    ).all()
    employee_ids = {
        i
        for r in rows
        for i in (
            r.sales_employee_id,
            r.technical_employee_id,
            r.responsible_technical_id,
        )
    }
    employee_ids.update(
        i
        for c in customers.values()
        for i in (c.sales_employee_id, c.technical_employee_id)
    )
    employee_ids.update(s.author_id for s in supplements)
    names = {
        e.id: e.name
        for e in session.exec(
            select(Employee).where(col(Employee.id).in_(employee_ids))
        ).all()
    }
    product_map: dict[uuid.UUID, list[ProductView]] = {i: [] for i in ids}
    supplement_map: dict[uuid.UUID, list[SupplementView]] = {i: [] for i in ids}
    for p in products:
        product_map[p.service_id].append(
            ProductView(
                id=p.item_id, code=p.code, name=p.name, specification=p.specification
            )
        )
    for s in supplements:
        supplement_map[s.service_id].append(
            SupplementView(
                id=s.id,
                reason=s.reason,
                content=s.content,
                created_at=s.created_at,
                author_name=names.get(s.author_id, "历史员工"),
            )
        )
    result = []
    for obj in rows:
        customer = customers[obj.customer_id]
        result.append(
            ServiceView(
                **obj.model_dump(exclude={"request_id", "request_hash", "created_by"}),
                sales_name=names.get(obj.sales_employee_id, "历史员工"),
                technical_name=names.get(obj.technical_employee_id, "历史员工"),
                responsible_technical_name=names.get(
                    obj.responsible_technical_id, "历史员工"
                ),
                current_sales_id=customer.sales_employee_id,
                current_sales_name=names.get(customer.sales_employee_id, "历史员工"),
                current_technical_id=customer.technical_employee_id,
                current_technical_name=names.get(
                    customer.technical_employee_id, "历史员工"
                ),
                products=product_map[obj.id],
                supplements=supplement_map[obj.id],
            )
        )
    return result


def service_view(session: SessionDep, obj: ServiceRecord) -> ServiceView:
    return service_views(session, [obj])[0]


@router.get("/options", response_model=ServiceOptions)
def options(
    session: SessionDep,
    user: CurrentUser,
    customer_id: uuid.UUID | None = None,
    for_create: bool = False,
) -> ServiceOptions:
    require(session, user, "services.read")
    if for_create:
        require(session, user, "services.create")
    customers = session.exec(
        select(Customer)
        .where(
            customer_scope(session, user, "services.read"),
            customer_scope(session, user, "services.create") if for_create else true(),
            col(Customer.is_active).is_(True) if for_create else true(),
        )
        .limit(100)
    ).all()
    orders = (
        session.exec(
            select(SalesOrder)
            .where(
                col(SalesOrder.customer_id) == customer_id,
                col(SalesOrder.customer_id).in_([c.id for c in customers]),
                col(SalesOrder.status) != "draft",
            )
            .limit(100)
        ).all()
        if customer_id
        else []
    )
    products = session.exec(
        select(CatalogItem)
        .where(col(CatalogItem.is_active).is_(True))
        .order_by(col(CatalogItem.code))
        .limit(100)
    ).all()
    return ServiceOptions(
        customers=[
            CustomerOption(id=c.id, code=c.code, name=c.name) for c in customers
        ],
        products=[CustomerOption(id=p.id, code=p.code, name=p.name) for p in products],
        orders=[OrderOption(id=o.id, code=o.code) for o in orders],
    )


@router.get("/", response_model=ServicePage)
def records(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    customer_id: uuid.UUID | None = None,
    order_id: uuid.UUID | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> ServicePage:
    with read_context(session):
        require(session, user, "services.read")
        clauses = [service_filter(session, user)]
        if search:
            clauses.append(
                or_(
                    col(ServiceRecord.code).ilike(
                        "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                    ),
                    col(ServiceRecord.customer_name).ilike(
                        "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                    ),
                )
            )
        if customer_id:
            clauses.append(col(ServiceRecord.customer_id) == customer_id)
        if order_id:
            clauses.append(col(ServiceRecord.order_id) == order_id)
        count = session.exec(
            select(func.count()).select_from(ServiceRecord).where(*clauses)
        ).one()
        rows = session.exec(
            select(ServiceRecord)
            .where(*clauses)
            .order_by(col(ServiceRecord.created_at).desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return ServicePage(data=service_views(session, rows), count=count)


@router.post("/", response_model=ServiceView)
def create_record(
    data: ServiceCreate, session: SessionDep, user: CurrentUser
) -> ServiceView:
    return service_view(session, service.save_record(session, user, data))


@router.get("/{record_id}", response_model=ServiceView)
def record_detail(
    record_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> ServiceView:
    return service_view(session, service_access(session, user, record_id))


@router.put("/{record_id}", response_model=ServiceView)
def update_record(
    record_id: uuid.UUID, data: ServiceUpdate, session: SessionDep, user: CurrentUser
) -> ServiceView:
    return service_view(session, service.save_record(session, user, data, record_id))


@router.post("/{record_id}/{action}", response_model=ServiceView)
def record_action(
    record_id: uuid.UUID,
    action: Literal["submit", "cancel"],
    data: OrderAction,
    session: SessionDep,
    user: CurrentUser,
) -> ServiceView:
    return service_view(
        session, service.change_record(session, user, record_id, action, data)
    )


@router.post("/{record_id}/supplements/add", response_model=ServiceView)
def supplement(
    record_id: uuid.UUID, data: SupplementCreate, session: SessionDep, user: CurrentUser
) -> ServiceView:
    return service_view(session, service.supplement(session, user, record_id, data))


@router.get("/{record_id}/audit", response_model=list[AuditLog])
def record_audit(
    record_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    obj = service_access(session, user, record_id)
    supplements = select(col(ServiceSupplement.id)).where(
        col(ServiceSupplement.service_id) == obj.id
    )
    editable = session.exec(
        select(ServiceRecord).where(
            col(ServiceRecord.id) == obj.id,
            service_filter(session, user, "services.update"),
        )
    ).first()
    return list(
        session.exec(
            select(AuditLog)
            .where(
                or_(
                    col(AuditLog.object_id) == obj.id,
                    col(AuditLog.object_id).in_(supplements),
                ),
                col(AuditLog.object_type).in_(["service_record", "service_supplement"]),
                true() if editable else col(AuditLog.action) != "service.save",
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )
