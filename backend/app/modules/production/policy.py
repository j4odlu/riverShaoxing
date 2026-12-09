import uuid

from fastapi import HTTPException
from sqlalchemy import false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.inventory.models import StockDocument, Warehouse
from app.modules.inventory.policy import warehouse_filter
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.production.models import WorkOrder


def work_filter(
    session: Session, user: User, permission: str = "production.read"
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
    if "all" in scopes:
        return true()
    clauses = []
    if "department" in scopes:
        clauses.append(col(WorkOrder.department_id) == employee.department_id)
    if "own" in scopes:
        clauses.append(col(WorkOrder.owner_id) == employee.id)
    if permission == "production.read":
        wh = select(col(Warehouse.id)).where(warehouse_filter(session, user))
        linked = select(col(StockDocument.work_order_id)).where(
            col(StockDocument.warehouse_id).in_(wh)
        )
        clauses.append(col(WorkOrder.id).in_(linked))
    return or_(false(), *clauses)


def work_access(
    session: Session,
    user: User,
    work_order_id: uuid.UUID,
    permission: str = "production.read",
    lock: bool = False,
) -> WorkOrder:
    require(session, user, permission)
    query = select(WorkOrder).where(
        col(WorkOrder.id) == work_order_id, work_filter(session, user, permission)
    )
    if lock:
        query = query.with_for_update()
    obj = session.exec(query).first()
    if not obj:
        raise HTTPException(404, "生产工单不存在或无访问权限")
    return obj
