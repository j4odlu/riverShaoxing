import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.inventory.models import StockDocument, StockLine, Warehouse
from app.modules.inventory.policy import warehouse_filter
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.sales.models import (
    FulfillmentTask,
    OrderAction,
    SalesOrder,
    SalesOrderLine,
)
from app.modules.sales.policy import accessible_order
from app.modules.shipping.models import Shipment, ShipmentCreate, ShipmentLine
from app.modules.shipping.policy import shipment_access, shipment_filter
from app.modules.shipping.service import (
    create_shipment,
    post_shipment,
)

router = APIRouter(tags=["shipping"])


class ShipmentLineView(BaseModel):
    id: uuid.UUID
    order_line_id: uuid.UUID
    item_id: uuid.UUID
    item_code: str
    item_name: str
    specification: str
    quantity: Decimal
    unit_name: str


class ShipmentView(BaseModel):
    id: uuid.UUID
    code: str
    order_id: uuid.UUID
    order_code: str
    stock_document_id: uuid.UUID
    warehouse_id: uuid.UUID
    warehouse_name: str
    customer_code: str
    customer_name: str
    sales_employee_id: uuid.UUID
    recipient: str
    recipient_phone: str
    delivery_address: str
    shipping_date: date
    notes: str
    status: str
    version: int
    created_by: uuid.UUID
    created_at: datetime
    confirmed_at: datetime | None
    reversal_reason: str
    lines: list[ShipmentLineView]


class ShipmentPage(BaseModel):
    data: list[ShipmentView]
    count: int


class FulfillmentLine(BaseModel):
    order_line_id: uuid.UUID
    item_code: str
    item_name: str
    unit_name: str
    ordered: Decimal
    shipped: Decimal
    remaining: Decimal
    reversed: Decimal
    returned: Decimal = Decimal("0")


class FulfillmentView(BaseModel):
    status: str
    lines: list[FulfillmentLine]
    shipments: list[ShipmentView]


class SourceOrder(BaseModel):
    id: uuid.UUID
    code: str
    customer_name: str
    fulfillment: list[FulfillmentLine]


class WarehouseOption(BaseModel):
    id: uuid.UUID
    name: str


class ShipmentOptions(BaseModel):
    orders: list[SourceOrder]
    warehouses: list[WarehouseOption]


def fulfillment_for_orders(
    session: SessionDep, orders: list[SalesOrder]
) -> dict[uuid.UUID, list[FulfillmentLine]]:
    ids = [o.id for o in orders]
    result: dict[uuid.UUID, list[FulfillmentLine]] = {i: [] for i in ids}
    if not ids:
        return result
    quantities = session.exec(
        select(
            ShipmentLine.order_line_id,
            StockDocument.status,
            func.sum(StockLine.quantity),
        )
        .join(Shipment, col(Shipment.id) == col(ShipmentLine.shipment_id))
        .join(StockDocument, col(StockDocument.id) == col(Shipment.stock_document_id))
        .join(StockLine, col(StockLine.id) == col(ShipmentLine.stock_line_id))
        .where(
            col(Shipment.order_id).in_(ids),
            col(StockDocument.status).in_(["confirmed", "reversed"]),
        )
        .group_by(col(ShipmentLine.order_line_id), col(StockDocument.status))
    ).all()
    amounts = {(line_id, state): quantity for line_id, state, quantity in quantities}
    for r in session.exec(
        select(SalesOrderLine)
        .where(col(SalesOrderLine.order_id).in_(ids))
        .order_by(col(SalesOrderLine.line_number))
    ).all():
        shipped = amounts.get((r.id, "confirmed"), Decimal("0"))
        result[r.order_id].append(
            FulfillmentLine(
                order_line_id=r.id,
                item_code=r.item_code,
                item_name=r.item_name,
                unit_name=r.unit_name,
                ordered=r.quantity,
                shipped=shipped,
                remaining=r.quantity - shipped,
                reversed=amounts.get((r.id, "reversed"), Decimal("0")),
            )
        )
    return result


def fulfillment_lines(session: SessionDep, order: SalesOrder) -> list[FulfillmentLine]:
    return fulfillment_for_orders(session, [order])[order.id]


def shipment_view(session: SessionDep, obj: Shipment) -> ShipmentView:
    doc = session.get(StockDocument, obj.stock_document_id)
    order = session.get(SalesOrder, obj.order_id)
    assert doc and order
    warehouse = session.get(Warehouse, doc.warehouse_id)
    assert warehouse
    rows = session.exec(
        select(ShipmentLine, StockLine)
        .join(StockLine, col(StockLine.id) == col(ShipmentLine.stock_line_id))
        .where(col(ShipmentLine.shipment_id) == obj.id)
    ).all()
    return ShipmentView(
        **obj.model_dump(exclude={"request_id", "request_hash"}),
        order_code=order.code,
        warehouse_id=warehouse.id,
        warehouse_name=warehouse.name,
        shipping_date=doc.business_date,
        status=doc.status,
        version=doc.version,
        created_by=doc.created_by,
        created_at=doc.created_at,
        confirmed_at=doc.confirmed_at,
        reversal_reason=doc.reversal_reason,
        lines=[
            ShipmentLineView(
                id=line.id,
                order_line_id=line.order_line_id,
                item_id=stock.item_id,
                item_code=stock.item_code,
                item_name=stock.item_name,
                specification=line.specification,
                quantity=stock.quantity,
                unit_name=stock.unit_name,
            )
            for line, stock in rows
        ],
    )


@router.get("/shipments/options", response_model=ShipmentOptions)
def options(
    session: SessionDep, user: CurrentUser, search: str = Query("", max_length=100)
) -> ShipmentOptions:
    require(session, user, "shipments.create")
    employee = employee_for(session, user)
    all_scope = user.is_superuser or any(
        "shipments.create" in r.permissions and r.customer_scope == "all"
        for r in roles_for(session, user)
    )
    orders = session.exec(
        select(SalesOrder)
        .join(FulfillmentTask, col(FulfillmentTask.order_id) == col(SalesOrder.id))
        .where(
            col(FulfillmentTask.kind) == "warehouse",
            col(SalesOrder.status) == "confirmed",
            true()
            if all_scope
            else col(FulfillmentTask.department_id)
            == (employee.department_id if employee else None),
            col(SalesOrder.code).ilike(
                "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            ),
        )
        .order_by(col(SalesOrder.created_at).desc())
        .limit(100)
    ).all()
    warehouses = session.exec(
        select(Warehouse).where(
            warehouse_filter(session, user, "shipments.create"),
            col(Warehouse.is_active).is_(True),
        )
    ).all()
    if not warehouses:
        orders = []
    return ShipmentOptions(
        orders=[
            SourceOrder(
                id=o.id,
                code=o.code,
                customer_name=o.customer_name,
                fulfillment=fulfillment_lines(session, o),
            )
            for o in orders
        ],
        warehouses=[
            WarehouseOption(id=w.id, name=f"{w.code} · {w.name}") for w in warehouses
        ],
    )


@router.get("/shipments/", response_model=ShipmentPage)
def shipments(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    customer_id: uuid.UUID | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> ShipmentPage:
    require(session, user, "shipments.read")
    clauses = [shipment_filter(session, user)]
    if customer_id:
        clauses.append(
            col(Shipment.order_id).in_(
                select(col(SalesOrder.id)).where(
                    col(SalesOrder.customer_id) == customer_id
                )
            )
        )
    if search:
        clauses.append(
            col(Shipment.code).ilike(
                "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            )
        )
    count = session.exec(
        select(func.count()).select_from(Shipment).where(*clauses)
    ).one()
    rows = session.exec(
        select(Shipment)
        .join(StockDocument, col(StockDocument.id) == col(Shipment.stock_document_id))
        .where(*clauses)
        .order_by(col(StockDocument.created_at).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return ShipmentPage(data=[shipment_view(session, s) for s in rows], count=count)


@router.post("/shipments/", response_model=ShipmentView)
def create(
    data: ShipmentCreate, session: SessionDep, user: CurrentUser
) -> ShipmentView:
    return shipment_view(session, create_shipment(session, user, data))


@router.get("/shipments/{shipment_id}", response_model=ShipmentView)
def detail(
    shipment_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> ShipmentView:
    return shipment_view(session, shipment_access(session, user, shipment_id))


@router.post("/shipments/{shipment_id}/actions/{action}", response_model=ShipmentView)
def change(
    shipment_id: uuid.UUID,
    action: Literal["confirm", "cancel", "reverse"],
    data: OrderAction,
    session: SessionDep,
    user: CurrentUser,
) -> ShipmentView:
    return shipment_view(
        session, post_shipment(session, user, shipment_id, action, data)
    )


@router.get("/shipments/{shipment_id}/audit", response_model=list[AuditLog])
def audit(
    shipment_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    shipment_access(session, user, shipment_id)
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_type) == "shipment",
                col(AuditLog.object_id) == shipment_id,
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )


@router.get("/sales-orders/{order_id}/fulfillment", response_model=FulfillmentView)
def fulfillment(
    order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> FulfillmentView:
    order = accessible_order(session, user, order_id)
    lines = fulfillment_lines(session, order)
    state = (
        "completed"
        if lines and all(r.remaining == 0 for r in lines)
        else "partial"
        if any(r.shipped > 0 for r in lines)
        else "pending"
    )
    rows = session.exec(
        select(Shipment).where(col(Shipment.order_id) == order.id)
    ).all()
    return FulfillmentView(
        status=state, lines=lines, shipments=[shipment_view(session, s) for s in rows]
    )
