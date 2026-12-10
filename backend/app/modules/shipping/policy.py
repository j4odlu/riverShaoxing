import uuid

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.inventory.models import StockDocument, Warehouse
from app.modules.inventory.policy import warehouse_filter
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.sales.models import SalesOrder
from app.modules.sales.policy import order_filter
from app.modules.shipping.models import Shipment


def shipment_filter(
    session: Session, user: User, permission: str = "shipments.read"
) -> ColumnElement[bool]:
    if user.is_superuser:
        return true()
    employee = employee_for(session, user)
    scopes = {
        r.customer_scope
        for r in roles_for(session, user)
        if permission in r.permissions
    }
    if not employee or not scopes:
        return false()
    customer_orders = select(col(SalesOrder.id)).where(
        order_filter(session, user, permission)
    )
    warehouses = select(col(Warehouse.id)).where(
        warehouse_filter(session, user, permission)
    )
    docs = select(col(StockDocument.id)).where(
        col(StockDocument.warehouse_id).in_(warehouses)
    )
    return or_(
        col(Shipment.order_id).in_(customer_orders),
        and_(
            col(Shipment.stock_document_id).in_(docs),
            true()
            if "all" in scopes
            else col(Shipment.department_id) == employee.department_id,
        ),
    )


def shipment_access(
    session: Session,
    user: User,
    shipment_id: uuid.UUID,
    permission: str = "shipments.read",
) -> Shipment:
    require(session, user, permission)
    obj = session.exec(
        select(Shipment).where(
            col(Shipment.id) == shipment_id, shipment_filter(session, user, permission)
        )
    ).first()
    if not obj:
        raise HTTPException(404, "发货单不存在或无访问权限")
    return obj
