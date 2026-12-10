import hashlib
import json
import uuid
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem, UnitOfMeasure
from app.modules.inventory.models import StockDocument, StockLine
from app.modules.inventory.policy import warehouse_access
from app.modules.inventory.service import apply_movement
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.sales.models import (
    FulfillmentTask,
    OrderAction,
    SalesOrder,
    SalesOrderLine,
)
from app.modules.shipping.models import (
    Shipment,
    ShipmentCreate,
    ShipmentLine,
    ShippingEvent,
)
from app.modules.shipping.policy import shipment_access


def effective_quantities(
    session: Session, order_id: uuid.UUID, status: str = "confirmed"
) -> dict[uuid.UUID, Decimal]:
    result: dict[uuid.UUID, Decimal] = {}
    for line, stock in session.exec(
        select(ShipmentLine, StockLine)
        .join(Shipment, col(Shipment.id) == col(ShipmentLine.shipment_id))
        .join(StockDocument, col(StockDocument.id) == col(Shipment.stock_document_id))
        .join(StockLine, col(StockLine.id) == col(ShipmentLine.stock_line_id))
        .where(col(Shipment.order_id) == order_id, col(StockDocument.status) == status)
    ).all():
        result[line.order_line_id] = (
            result.get(line.order_line_id, Decimal("0")) + stock.quantity
        )
    return result


def source_access(
    session: Session, user: User, order: SalesOrder, permission: str
) -> FulfillmentTask:
    require(session, user, permission)
    task = session.exec(
        select(FulfillmentTask).where(
            col(FulfillmentTask.order_id) == order.id,
            col(FulfillmentTask.kind) == "warehouse",
        )
    ).first()
    employee = employee_for(session, user)
    all_scope = user.is_superuser or any(
        permission in r.permissions and r.customer_scope == "all"
        for r in roles_for(session, user)
    )
    if not task or (
        not all_scope and (not employee or employee.department_id != task.department_id)
    ):
        raise HTTPException(404, "订单仓库任务不在授权范围")
    return task


def create_shipment(session: Session, user: User, data: ShipmentCreate) -> Shipment:
    require(session, user, "shipments.create")
    order = session.exec(
        select(SalesOrder).where(col(SalesOrder.id) == data.order_id).with_for_update()
    ).first()
    if not order:
        raise HTTPException(404, "来源订单不存在")
    task = source_access(session, user, order, "shipments.create")
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    existing = session.exec(
        select(Shipment).where(col(Shipment.request_id) == data.request_id)
    ).first()
    if existing:
        doc = session.get(StockDocument, existing.stock_document_id)
        if not doc or doc.created_by != user.id or existing.request_hash != digest:
            raise HTTPException(409, "发货请求标识被其他内容使用")
        return shipment_access(session, user, existing.id, "shipments.create")
    warehouse = warehouse_access(
        session, user, data.warehouse_id, "shipments.create", lock=True
    )
    if (
        not warehouse.is_active
        or order.status != "confirmed"
        or task.status == "cancelled"
    ):
        raise HTTPException(409, "订单或仓库不允许创建发货")
    if len({r.order_line_id for r in data.lines}) != len(data.lines):
        raise HTTPException(422, "同一订单明细不得重复录入")
    sent = effective_quantities(session, order.id)
    doc = StockDocument(
        code=data.code.upper(),
        request_id=data.request_id,
        request_hash=digest,
        warehouse_id=warehouse.id,
        kind="sales_issue",
        business_date=data.shipping_date,
        source_description=f"销售出库 {order.code}",
        created_by=user.id,
    )
    obj = Shipment(
        code=data.code.upper(),
        request_id=data.request_id,
        request_hash=digest,
        order_id=order.id,
        stock_document_id=doc.id,
        task_id=task.id,
        department_id=task.department_id,
        customer_code=order.customer_code,
        customer_name=order.customer_name,
        sales_employee_id=order.sales_employee_id,
        recipient=order.recipient,
        recipient_phone=order.recipient_phone,
        delivery_address=order.delivery_address,
        notes=data.notes,
    )
    try:
        session.add(doc)
        session.flush()
        session.add(obj)
        session.flush()
        for entry in data.lines:
            source = session.get(SalesOrderLine, entry.order_line_id)
            if (
                not source
                or source.order_id != order.id
                or entry.quantity > source.quantity - sent.get(source.id, Decimal("0"))
            ):
                raise HTTPException(409, "发货明细无效或超过订单剩余待发量")
            item = session.get(CatalogItem, source.item_id)
            unit = session.get(UnitOfMeasure, item.unit_id) if item else None
            if (
                not item
                or not unit
                or not item.is_active
                or not item.is_stocked
                or unit.name != source.unit_name
            ):
                raise HTTPException(422, "物品库存属性或交易单位无效")
            stock = StockLine(
                document_id=doc.id,
                item_id=item.id,
                item_code=source.item_code,
                item_name=source.item_name,
                unit_id=item.unit_id,
                unit_name=source.unit_name,
                quantity=entry.quantity,
            )
            session.add(stock)
            session.flush()
            session.add(
                ShipmentLine(
                    shipment_id=obj.id,
                    order_line_id=source.id,
                    stock_line_id=stock.id,
                    specification=source.specification,
                )
            )
        task.status, task.received_by, task.received_at = (
            "received",
            user.id,
            task.received_at or get_datetime_utc(),
        )
        session.add(task)
        record(
            session,
            user,
            "shipment.create",
            "shipment",
            obj.id,
            obj.code,
            {},
            {"order_code": order.code, "status": "draft"},
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "发货单号或请求重复，已回滚")
    session.refresh(obj)
    return obj


def post_shipment(
    session: Session, user: User, shipment_id: uuid.UUID, action: str, data: OrderAction
) -> Shipment:
    permission = {
        "confirm": "shipments.confirm",
        "reverse": "shipments.reverse",
        "cancel": "shipments.create",
    }[action]
    initial = shipment_access(session, user, shipment_id, permission)
    order = session.exec(
        select(SalesOrder)
        .where(col(SalesOrder.id) == initial.order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    obj = session.exec(
        select(Shipment)
        .where(col(Shipment.id) == shipment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    doc = session.exec(
        select(StockDocument)
        .where(col(StockDocument.id) == obj.stock_document_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    warehouse_access(session, user, doc.warehouse_id, permission)
    target, expected = {
        "confirm": ("confirmed", "draft"),
        "cancel": ("cancelled", "draft"),
        "reverse": ("reversed", "confirmed"),
    }[action]
    if doc.status == target:
        return obj
    if (
        doc.status != expected
        or doc.version != data.version
        or (action != "confirm" and not data.reason.strip())
    ):
        raise HTTPException(409, "请检查发货状态、版本及操作原因")
    if order.status != "confirmed":
        raise HTTPException(409, "未确认或取消订单不能发货")
    if action == "reverse":
        from app.modules.shipping.logistics_models import Tracking

        handed = session.exec(
            select(Tracking).where(
                col(Tracking.shipment_id) == obj.id,
                col(Tracking.handoff_at).is_not(None),
            )
        ).first()
        if handed:
            raise HTTPException(
                409, "已经实际交物流，不能作为未交付错误直接冲销；请等待正式退货规则"
            )
        latest = session.exec(
            select(Shipment)
            .join(
                StockDocument, col(StockDocument.id) == col(Shipment.stock_document_id)
            )
            .where(
                col(Shipment.order_id) == order.id,
                col(StockDocument.status) == "confirmed",
            )
            .order_by(col(StockDocument.confirmed_at).desc(), col(Shipment.id).desc())
        ).first()
        if latest is None or latest.id != obj.id:
            raise HTTPException(409, "仅能从最后一笔有效发货开始逐笔冲销")
    try:
        if action == "confirm":
            sent = effective_quantities(session, order.id)
            for line, stock in session.exec(
                select(ShipmentLine, StockLine)
                .join(StockLine, col(StockLine.id) == col(ShipmentLine.stock_line_id))
                .where(col(ShipmentLine.shipment_id) == obj.id)
            ).all():
                source = session.get(SalesOrderLine, line.order_line_id)
                if (
                    not source
                    or stock.quantity + sent.get(source.id, Decimal("0"))
                    > source.quantity
                ):
                    raise HTTPException(409, "超过订单剩余待发数量")
        from app.modules.finance.service import (
            allocate_shipment,
            reverse_shipment_finance,
        )

        if action == "reverse":
            reverse_shipment_finance(session, user, obj, data.reason)
        if action != "cancel":
            doc.reversal_reason = data.reason if action == "reverse" else ""
            apply_movement(session, user, doc, action == "reverse")
            session.add(ShippingEvent(shipment_id=obj.id, kind=action))
        doc.status, doc.version = target, doc.version + 1
        doc.confirmed_at = doc.confirmed_at or (
            get_datetime_utc() if action == "confirm" else None
        )
        session.add(doc)
        session.flush()
        if action == "confirm":
            allocate_shipment(session, user, obj)
        from app.modules.shipping.dispatch import sync_deadline

        sync_deadline(session, order)
        if action == "reverse":
            for tracking in session.exec(
                select(Tracking).where(col(Tracking.shipment_id) == obj.id)
            ).all():
                record(
                    session,
                    user,
                    "logistics.auto_cancel",
                    "logistics",
                    tracking.id,
                    tracking.tracking_number,
                    {"status": tracking.status, "version": tracking.version},
                    {
                        "status": "cancelled",
                        "version": tracking.version + 1,
                        "reason": data.reason,
                        "shipment_code": obj.code,
                    },
                )
                tracking.updated_at = get_datetime_utc()
                tracking.status = "cancelled"
                tracking.version += 1
                session.add(tracking)
        record(
            session,
            user,
            f"shipment.{action}",
            "shipment",
            obj.id,
            obj.code,
            {"status": expected},
            {"status": target, "reason": data.reason},
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "发货事务失败，库存及单据已完整回滚")
    session.refresh(obj)
    return obj
