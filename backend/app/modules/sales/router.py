import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.customers.service import accessible as accessible_customer
from app.modules.organization.models import Department
from app.modules.organization.policy import require
from app.modules.organization.read_context import read_context
from app.modules.sales import service
from app.modules.sales.models import (
    FulfillmentTask,
    OrderAction,
    OrderCreate,
    OrderUpdate,
    SalesOrder,
    SalesOrderLine,
)
from app.modules.sales.policy import accessible_order, order_filter, task_filter

router = APIRouter(tags=["sales"])


class LineView(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    line_number: int
    item_code: str
    item_name: str
    specification: str
    quantity: Decimal
    unit_name: str


class TaskSummary(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    kind: str
    department_id: uuid.UUID
    status: str
    created_at: datetime
    received_at: datetime | None


class OrderView(BaseModel):
    id: uuid.UUID
    code: str
    customer_id: uuid.UUID
    customer_code: str
    customer_name: str
    sales_employee_id: uuid.UUID
    order_date: date
    delivery_date: date
    recipient: str
    recipient_phone: str
    delivery_address: str
    notes: str
    status: str
    version: int
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None
    cancel_reason: str
    lines: list[LineView]
    tasks: list[TaskSummary]


class OrderPage(BaseModel):
    data: list[OrderView]
    count: int


class PriceLine(BaseModel):
    id: uuid.UUID
    unit_price: Decimal
    amount: Decimal


class OrderPricing(BaseModel):
    total_amount: Decimal
    currency: str = "CNY"
    pricing_policy: str
    lines: list[PriceLine]


class TaskView(TaskSummary):
    order_code: str
    order_status: str
    customer_name: str
    delivery_date: date
    department_name: str
    lines: list[LineView]
    recipient: str | None = None
    recipient_phone: str | None = None
    delivery_address: str | None = None


class TaskPage(BaseModel):
    data: list[TaskView]
    count: int


class ProductionProgress(BaseModel):
    id: uuid.UUID
    code: str
    order_line_id: uuid.UUID
    item_code: str
    item_name: str
    unit_name: str
    planned_quantity: Decimal
    completed_quantity: Decimal
    received_quantity: Decimal
    rejected_quantity: Decimal
    status: str


@router.get(
    "/sales-orders/{order_id}/production-progress",
    response_model=list[ProductionProgress],
)
def production_progress(
    order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[ProductionProgress]:
    from app.modules.production.models import WorkOrder
    from app.modules.sales.models import SalesOrderLine

    accessible_order(session, user, order_id)
    source = select(col(SalesOrderLine.id)).where(
        col(SalesOrderLine.order_id) == order_id
    )
    return [
        ProductionProgress.model_validate(w, from_attributes=True)
        for w in session.exec(
            select(WorkOrder)
            .where(col(WorkOrder.order_line_id).in_(source))
            .order_by(col(WorkOrder.created_at))
        ).all()
    ]


def summary(task: FulfillmentTask) -> TaskSummary:
    return TaskSummary.model_validate(task, from_attributes=True)


def order_views(session: SessionDep, orders: list[SalesOrder]) -> list[OrderView]:
    if not orders:
        return []
    ids = [o.id for o in orders]
    lines = session.exec(
        select(SalesOrderLine)
        .where(col(SalesOrderLine.order_id).in_(ids))
        .order_by(col(SalesOrderLine.line_number))
    ).all()
    tasks = session.exec(
        select(FulfillmentTask).where(col(FulfillmentTask.order_id).in_(ids))
    ).all()
    line_map: dict[uuid.UUID, list[LineView]] = {i: [] for i in ids}
    task_map: dict[uuid.UUID, list[TaskSummary]] = {i: [] for i in ids}
    for line in lines:
        line_map[line.order_id].append(
            LineView.model_validate(line, from_attributes=True)
        )
    for task in tasks:
        if task.order_id:
            task_map[task.order_id].append(summary(task))
    return [
        OrderView.model_validate(
            {
                **order.model_dump(),
                "lines": line_map[order.id],
                "tasks": task_map[order.id],
            }
        )
        for order in orders
    ]


def order_view(session: SessionDep, order: SalesOrder) -> OrderView:
    return order_views(session, [order])[0]


@router.get("/sales-orders/", response_model=OrderPage)
def orders(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=200),
    customer_id: uuid.UUID | None = None,
    status: Literal["draft", "confirmed", "cancelled"] | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> OrderPage:
    with read_context(session):
        require(session, user, "orders.read")
        conditions = [order_filter(session, user)]
        if customer_id:
            accessible_customer(session, user, customer_id)
            conditions.append(col(SalesOrder.customer_id) == customer_id)
        if status:
            conditions.append(col(SalesOrder.status) == status)
        if search:
            value = (
                "%"
                + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                + "%"
            )
            conditions.append(
                or_(
                    col(SalesOrder.code).ilike(value),
                    col(SalesOrder.customer_name).ilike(value),
                )
            )
        count = session.exec(
            select(func.count()).select_from(SalesOrder).where(*conditions)
        ).one()
        rows = session.exec(
            select(SalesOrder)
            .where(*conditions)
            .order_by(col(SalesOrder.created_at).desc(), col(SalesOrder.id))
            .offset(offset)
            .limit(limit)
        ).all()
        return OrderPage(data=order_views(session, list(rows)), count=count)


@router.post("/sales-orders/", response_model=OrderView)
def create(data: OrderCreate, session: SessionDep, user: CurrentUser) -> OrderView:
    return order_view(session, service.save_order(session, user, data))


@router.get("/sales-orders/{order_id}", response_model=OrderView)
def detail(order_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> OrderView:
    with read_context(session):
        return order_view(session, accessible_order(session, user, order_id))


@router.put("/sales-orders/{order_id}", response_model=OrderView)
def update(
    order_id: uuid.UUID, data: OrderUpdate, session: SessionDep, user: CurrentUser
) -> OrderView:
    return order_view(session, service.save_order(session, user, data, order_id))


@router.post("/sales-orders/{order_id}/confirm", response_model=OrderView)
def confirm(
    order_id: uuid.UUID, data: OrderAction, session: SessionDep, user: CurrentUser
) -> OrderView:
    return order_view(session, service.confirm_order(session, user, order_id, data))


@router.post("/sales-orders/{order_id}/cancel", response_model=OrderView)
def cancel(
    order_id: uuid.UUID, data: OrderAction, session: SessionDep, user: CurrentUser
) -> OrderView:
    return order_view(session, service.cancel_order(session, user, order_id, data))


@router.get("/sales-orders/{order_id}/pricing", response_model=OrderPricing)
def pricing(
    order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> OrderPricing:
    order = accessible_order(session, user, order_id, "orders.price")
    return OrderPricing(
        total_amount=order.total_amount,
        pricing_policy=order.pricing_policy,
        lines=[
            PriceLine.model_validate(line, from_attributes=True)
            for line in service.lines_for(session, order.id)
        ],
    )


@router.get("/sales-orders/{order_id}/audit", response_model=list[AuditLog])
def audit(
    order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    accessible_order(session, user, order_id, "orders.price")
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_type) == "sales_order",
                col(AuditLog.object_id) == order_id,
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )


def task_view(session: SessionDep, task: FulfillmentTask) -> TaskView:
    assert task.order_id is not None
    order = session.get(SalesOrder, task.order_id)
    assert order
    department = session.get(Department, task.department_id)
    values = summary(task).model_dump()
    values.update(
        order_code=order.code,
        order_status=order.status,
        customer_name=order.customer_name,
        delivery_date=order.delivery_date,
        department_name=department.name if department else "历史部门",
        lines=[
            LineView.model_validate(line, from_attributes=True)
            for line in service.lines_for(session, order.id)
        ],
    )
    if task.kind == "warehouse":
        values.update(
            recipient=order.recipient,
            recipient_phone=order.recipient_phone,
            delivery_address=order.delivery_address,
        )
    return TaskView.model_validate(values)


@router.get("/department-tasks/", response_model=TaskPage)
def tasks(
    session: SessionDep,
    user: CurrentUser,
    kind: Literal["production", "warehouse"] | None = None,
    search: str = Query("", max_length=50),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> TaskPage:
    require(session, user, "tasks.read")
    conditions = [task_filter(session, user)]
    if kind:
        conditions.append(col(FulfillmentTask.kind) == kind)
    if search:
        matching_orders = select(col(SalesOrder.id)).where(
            col(SalesOrder.code).ilike(
                "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            )
        )
        conditions.append(col(FulfillmentTask.order_id).in_(matching_orders))
    count = session.exec(
        select(func.count()).select_from(FulfillmentTask).where(*conditions)
    ).one()
    rows = session.exec(
        select(FulfillmentTask)
        .where(*conditions)
        .order_by(col(FulfillmentTask.created_at).desc(), col(FulfillmentTask.id))
        .offset(offset)
        .limit(limit)
    ).all()
    return TaskPage(data=[task_view(session, t) for t in rows], count=count)


@router.post("/department-tasks/{task_id}/receive", response_model=TaskView)
def receive(task_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> TaskView:
    return task_view(session, service.receive_task(session, user, task_id))
