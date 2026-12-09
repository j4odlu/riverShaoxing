import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.inventory.models import StockDocument, Warehouse
from app.modules.inventory.policy import warehouse_filter
from app.modules.inventory.router import StockView, view_document
from app.modules.organization.models import Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.production.models import MaterialCreate, WorkOrder, WorkOrderCreate
from app.modules.production.policy import work_access, work_filter
from app.modules.production.service import (
    change_work_order,
    create_work_order,
    material_document,
    post_material,
)
from app.modules.sales.models import (
    FulfillmentTask,
    OrderAction,
    SalesOrder,
    SalesOrderLine,
)

router = APIRouter(prefix="/production", tags=["production"])


class WorkView(BaseModel):
    id: uuid.UUID
    code: str
    order_line_id: uuid.UUID
    task_id: uuid.UUID
    item_id: uuid.UUID
    item_code: str
    item_name: str
    specification: str
    unit_name: str
    planned_quantity: Decimal
    completed_quantity: Decimal
    received_quantity: Decimal
    department_id: uuid.UUID
    owner_id: uuid.UUID
    start_date: date
    due_date: date
    status: str
    notes: str
    version: int
    created_at: datetime
    documents: list[StockView]


class WorkPage(BaseModel):
    data: list[WorkView]
    count: int


class ProductionOption(BaseModel):
    order_line_id: uuid.UUID
    order_code: str
    item_name: str
    item_code: str
    unit_name: str
    quantity: Decimal
    remaining: Decimal


class NamedOption(BaseModel):
    id: uuid.UUID
    name: str


class Options(BaseModel):
    lines: list[ProductionOption]
    employees: list[NamedOption]
    warehouses: list[NamedOption]


def work_view(session: SessionDep, user: CurrentUser, obj: WorkOrder) -> WorkView:
    query = select(StockDocument).where(col(StockDocument.work_order_id) == obj.id)
    can_manage = session.exec(
        select(WorkOrder).where(
            col(WorkOrder.id) == obj.id, work_filter(session, user, "production.manage")
        )
    ).first()
    if not can_manage:
        query = query.where(
            col(StockDocument.warehouse_id).in_(
                select(col(Warehouse.id)).where(warehouse_filter(session, user))
            )
        )
    values = obj.model_dump()
    values["documents"] = [
        view_document(session, d)
        for d in session.exec(query.order_by(col(StockDocument.created_at))).all()
    ]
    return WorkView.model_validate(values)


@router.get("/options", response_model=Options)
def options(
    session: SessionDep, user: CurrentUser, search: str = Query("", max_length=100)
) -> Options:
    require(session, user, "production.manage")
    employee = employee_for(session, user)
    all_scope = user.is_superuser or any(
        "production.manage" in r.permissions and r.customer_scope == "all"
        for r in roles_for(session, user)
    )
    department = (
        true()
        if all_scope
        else col(FulfillmentTask.department_id)
        == (employee.department_id if employee else None)
    )
    rows = session.exec(
        select(SalesOrderLine, SalesOrder)
        .join(SalesOrder, col(SalesOrder.id) == col(SalesOrderLine.order_id))
        .join(FulfillmentTask, col(FulfillmentTask.order_id) == col(SalesOrder.id))
        .where(
            col(FulfillmentTask.kind) == "production",
            col(SalesOrder.status) == "confirmed",
            department,
            col(SalesOrder.code).ilike(
                "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            ),
        )
        .order_by(col(SalesOrder.created_at).desc())
        .limit(100)
    ).all()
    lines = []
    for line, order in rows:
        allocated = session.exec(
            select(func.coalesce(func.sum(col(WorkOrder.planned_quantity)), 0)).where(
                col(WorkOrder.order_line_id) == line.id,
                col(WorkOrder.status) != "cancelled",
            )
        ).one()
        lines.append(
            ProductionOption(
                order_line_id=line.id,
                order_code=order.code,
                item_name=line.item_name,
                item_code=line.item_code,
                unit_name=line.unit_name,
                quantity=line.quantity,
                remaining=line.quantity - allocated,
            )
        )
    employees = session.exec(
        select(Employee).where(
            col(Employee.is_active).is_(True),
            true()
            if all_scope
            else col(Employee.department_id)
            == (employee.department_id if employee else None),
        )
    ).all()
    return Options(
        lines=lines,
        employees=[NamedOption(id=e.id, name=e.name) for e in employees],
        warehouses=[
            NamedOption(id=w.id, name=f"{w.code} · {w.name}")
            for w in session.exec(
                select(Warehouse).where(col(Warehouse.is_active).is_(True))
            ).all()
        ],
    )


@router.get("/work-orders", response_model=WorkPage)
def works(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> WorkPage:
    require(session, user, "production.read")
    conditions = [work_filter(session, user)]
    if search:
        conditions.append(
            col(WorkOrder.code).ilike(
                "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            )
        )
    count = session.exec(
        select(func.count()).select_from(WorkOrder).where(*conditions)
    ).one()
    rows = session.exec(
        select(WorkOrder)
        .where(*conditions)
        .order_by(col(WorkOrder.created_at).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return WorkPage(data=[work_view(session, user, obj) for obj in rows], count=count)


@router.post("/work-orders", response_model=WorkView)
def create(data: WorkOrderCreate, session: SessionDep, user: CurrentUser) -> WorkView:
    return work_view(session, user, create_work_order(session, user, data))


@router.get("/work-orders/{work_order_id}", response_model=WorkView)
def detail(
    work_order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> WorkView:
    return work_view(session, user, work_access(session, user, work_order_id))


@router.post("/work-orders/{work_order_id}/actions/{action}", response_model=WorkView)
def change(
    work_order_id: uuid.UUID,
    action: Literal["release", "cancel"],
    data: OrderAction,
    session: SessionDep,
    user: CurrentUser,
) -> WorkView:
    return work_view(
        session,
        user,
        change_work_order(
            session, user, work_order_id, action, data.version, data.reason
        ),
    )


@router.post("/work-orders/{work_order_id}/materials", response_model=StockView)
def materials(
    work_order_id: uuid.UUID,
    data: MaterialCreate,
    session: SessionDep,
    user: CurrentUser,
) -> StockView:
    return view_document(session, material_document(session, user, work_order_id, data))


@router.post("/stock-documents/{document_id}/{action}", response_model=StockView)
def post_stock(
    document_id: uuid.UUID,
    action: Literal["confirm", "reverse"],
    data: OrderAction,
    session: SessionDep,
    user: CurrentUser,
) -> StockView:
    return view_document(
        session,
        post_material(
            session, user, document_id, data.version, action == "reverse", data.reason
        ),
    )
