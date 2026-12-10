import hashlib
import json
import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem, ItemCategory, UnitOfMeasure
from app.modules.customers.service import accessible as accessible_customer
from app.modules.organization.policy import require
from app.modules.organization.service import commit
from app.modules.sales.models import (
    FulfillmentTask,
    OrderAction,
    OrderCreate,
    OrderInput,
    OrderLineInput,
    OrderRouting,
    OrderUpdate,
    SalesOrder,
    SalesOrderLine,
)
from app.modules.sales.policy import accessible_order, task_filter

MAX_AMOUNT = Decimal("9999999999999999.99")


def lines_for(session: Session, order_id: uuid.UUID) -> list[SalesOrderLine]:
    return list(
        session.exec(
            select(SalesOrderLine)
            .where(col(SalesOrderLine.order_id) == order_id)
            .order_by(col(SalesOrderLine.line_number))
        ).all()
    )


def snapshot(session: Session, order: SalesOrder) -> dict[str, Any]:
    return {
        "code": order.code,
        "customer_name": order.customer_name,
        "status": order.status,
        "notes": order.notes,
        "recipient": order.recipient,
        "recipient_phone": order.recipient_phone,
        "delivery_address": order.delivery_address,
        "order_date": order.order_date.isoformat(),
        "delivery_date": order.delivery_date.isoformat(),
        "total_amount": str(order.total_amount),
        "lines": [
            line.model_dump(mode="json") for line in lines_for(session, order.id)
        ],
    }


def build_lines(
    session: Session, data: OrderInput, order_id: uuid.UUID
) -> tuple[list[SalesOrderLine], Decimal]:
    ids = {line.item_id for line in data.lines}
    items = {
        i.id: i
        for i in session.exec(
            select(CatalogItem)
            .where(col(CatalogItem.id).in_(ids))
            .order_by(col(CatalogItem.id))
            .with_for_update()
        ).all()
    }
    result, total = [], Decimal("0.00")
    for number, line in enumerate(data.lines, 1):
        item = items.get(line.item_id)
        if not item or not item.is_active or not item.is_sellable:
            raise HTTPException(422, "物品不存在、已停用或不允许销售")
        unit = session.get(UnitOfMeasure, item.unit_id)
        category = session.get(ItemCategory, item.category_id)
        if not unit or not unit.is_active or not category or not category.is_active:
            raise HTTPException(422, "物品单位或分类已停用")
        amount = (line.quantity * line.unit_price).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        total += amount
        if amount > MAX_AMOUNT or total > MAX_AMOUNT:
            raise HTTPException(422, "订单金额超出允许范围")
        result.append(
            SalesOrderLine(
                order_id=order_id,
                line_number=number,
                item_id=item.id,
                item_code=item.code,
                item_name=item.name,
                specification=item.specification,
                unit_name=unit.name,
                quantity=line.quantity,
                unit_price=line.unit_price,
                amount=amount,
            )
        )
    return result, total


def save_order(
    session: Session,
    user: User,
    data: OrderCreate | OrderUpdate,
    order_id: uuid.UUID | None = None,
) -> SalesOrder:
    permission = "orders.update" if order_id else "orders.create"
    require(session, user, permission)
    require(session, user, "orders.read")
    require(session, user, "orders.price")
    order = (
        accessible_order(session, user, order_id, permission, lock=True)
        if order_id
        else None
    )
    if order and (
        order.status != "draft"
        or not isinstance(data, OrderUpdate)
        or order.version != data.version
    ):
        raise HTTPException(409, "仅可修改当前版本的草稿订单")
    customer = accessible_customer(session, user, data.customer_id, permission)
    accessible_customer(session, user, customer.id)
    accessible_customer(session, user, customer.id, "orders.price")
    if order:
        accessible_order(session, user, order.id, "orders.price")
    if not customer.is_active:
        raise HTTPException(422, "客户已停用")
    request_hash = hashlib.sha256(
        json.dumps(
            data.model_dump(mode="json"), sort_keys=True, ensure_ascii=False
        ).encode()
    ).hexdigest()
    if isinstance(data, OrderCreate):
        existing = session.exec(
            select(SalesOrder).where(col(SalesOrder.request_id) == data.request_id)
        ).first()
        if existing:
            return replay(session, user, existing, request_hash)
    before = snapshot(session, order) if order else {}
    values = data.model_dump(exclude={"lines", "request_id", "version"})
    values.update(
        code=data.code.upper(),
        customer_code=customer.code,
        customer_name=customer.name,
        sales_employee_id=customer.sales_employee_id,
    )
    if order:
        order.sqlmodel_update(values)
        order.updated_at = get_datetime_utc()
        order.version += 1
    else:
        assert isinstance(data, OrderCreate)
        order = SalesOrder(
            **values,
            created_by=user.id,
            request_id=data.request_id,
            request_hash=request_hash,
            total_amount=Decimal("0.00"),
        )
    with session.no_autoflush:
        new_lines, total = build_lines(session, data, order.id)
    order.total_amount = total
    session.add(order)
    try:
        session.flush()
        if order_id:
            session.exec(
                delete(SalesOrderLine).where(col(SalesOrderLine.order_id) == order.id)
            )
        for line in new_lines:
            session.add(line)
        session.flush()
        record(
            session,
            user,
            "order.update" if order_id else "order.create",
            "sales_order",
            order.id,
            order.code,
            before,
            snapshot(session, order),
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        if isinstance(data, OrderCreate):
            existing = session.exec(
                select(SalesOrder).where(col(SalesOrder.request_id) == data.request_id)
            ).first()
            if existing:
                return replay(session, user, existing, request_hash)
        raise HTTPException(409, "订单编号重复或关联数据冲突")
    session.refresh(order)
    return order


def replay(
    session: Session, user: User, existing: SalesOrder, request_hash: str
) -> SalesOrder:
    if existing.created_by != user.id or existing.request_hash != request_hash:
        raise HTTPException(409, "提交标识已被其他请求使用")
    return accessible_order(session, user, existing.id, "orders.create")


def confirm_order(
    session: Session, user: User, order_id: uuid.UUID, data: OrderAction
) -> SalesOrder:
    order = accessible_order(session, user, order_id, "orders.confirm", lock=True)
    if order.status == "confirmed":
        return order
    if order.status != "draft" or order.version != data.version:
        raise HTTPException(409, "订单状态或版本不允许确认")
    customer = accessible_customer(session, user, order.customer_id, "orders.confirm")
    if not customer.is_active:
        raise HTTPException(422, "客户已停用")
    routing = session.get(OrderRouting, 1)
    if not routing:
        raise HTTPException(422, "请先配置生产及仓库责任部门")
    before = snapshot(session, order)
    current_lines = lines_for(session, order.id)
    # Refresh current master snapshots exactly once at confirmation; thereafter immutable.
    data_for_lines = OrderInput(
        code=order.code,
        customer_id=order.customer_id,
        order_date=order.order_date,
        delivery_date=order.delivery_date,
        recipient=order.recipient,
        recipient_phone=order.recipient_phone,
        delivery_address=order.delivery_address,
        notes=order.notes,
        lines=[
            OrderLineInput(
                item_id=line.item_id, quantity=line.quantity, unit_price=line.unit_price
            )
            for line in current_lines
        ],
    )
    snapshots, total = build_lines(session, data_for_lines, order.id)
    for line, new in zip(current_lines, snapshots, strict=True):
        line.item_code, line.item_name, line.specification, line.unit_name = (
            new.item_code,
            new.item_name,
            new.specification,
            new.unit_name,
        )
        session.add(line)
    order.customer_code, order.customer_name, order.sales_employee_id = (
        customer.code,
        customer.name,
        customer.sales_employee_id,
    )
    order.total_amount = total
    order.status, order.confirmed_at, order.updated_at = (
        "confirmed",
        get_datetime_utc(),
        get_datetime_utc(),
    )
    order.version += 1
    session.add(order)
    for kind, department_id in (
        ("production", routing.production_department_id),
        ("warehouse", routing.warehouse_department_id),
    ):
        session.add(
            FulfillmentTask(order_id=order.id, department_id=department_id, kind=kind)
        )
    with session.no_autoflush:
        record(
            session,
            user,
            "order.confirm",
            "sales_order",
            order.id,
            order.code,
            before,
            snapshot(session, order),
        )
    commit(session)
    session.refresh(order)
    return order


def cancel_order(
    session: Session, user: User, order_id: uuid.UUID, data: OrderAction
) -> SalesOrder:
    order = accessible_order(session, user, order_id, "orders.cancel", lock=True)
    if order.status == "cancelled":
        return order
    if order.version != data.version or not data.reason.strip():
        raise HTTPException(409, "请提供当前版本及取消原因")
    from app.modules.inventory.models import StockDocument
    from app.modules.shipping.models import Shipment

    history = session.exec(
        select(Shipment)
        .join(StockDocument, col(StockDocument.id) == col(Shipment.stock_document_id))
        .where(
            col(Shipment.order_id) == order.id,
            col(StockDocument.status).in_(["confirmed", "reversed"]),
        )
    ).first()
    if history:
        raise HTTPException(409, "订单已有实际发货历史，不能直接取消")
    tasks = session.exec(
        select(FulfillmentTask)
        .where(col(FulfillmentTask.order_id) == order.id)
        .with_for_update()
    ).all()
    if any(t.status == "received" for t in tasks):
        raise HTTPException(409, "已有部门接收任务，需要另行协调，不能直接取消")
    before = {"status": order.status}
    order.status, order.cancelled_at, order.updated_at = (
        "cancelled",
        get_datetime_utc(),
        get_datetime_utc(),
    )
    order.cancel_reason, order.version = data.reason, order.version + 1
    session.add(order)
    for task in tasks:
        task.status = "cancelled"
        session.add(task)
    record(
        session,
        user,
        "order.cancel",
        "sales_order",
        order.id,
        order.code,
        before,
        {"status": order.status, "cancel_reason": data.reason},
    )
    commit(session)
    session.refresh(order)
    return order


def receive_task(session: Session, user: User, task_id: uuid.UUID) -> FulfillmentTask:
    require(session, user, "tasks.receive")
    require(session, user, "tasks.read")
    task = session.exec(
        select(FulfillmentTask).where(
            col(FulfillmentTask.id) == task_id, task_filter(session, user)
        )
    ).first()
    if not task:
        raise HTTPException(404, "任务不存在或无访问权限")
    order = session.exec(
        select(SalesOrder).where(col(SalesOrder.id) == task.order_id).with_for_update()
    ).one()
    session.refresh(task)
    if order.status != "confirmed" or task.status == "cancelled":
        raise HTTPException(409, "订单或任务已取消")
    if task.status == "received":
        return task
    task.status, task.received_by, task.received_at = (
        "received",
        user.id,
        get_datetime_utc(),
    )
    session.add(task)
    record(
        session,
        user,
        "task.receive",
        "fulfillment_task",
        task.id,
        order.code,
        {"status": "pending"},
        {"status": "received"},
    )
    commit(session)
    session.refresh(task)
    return task
