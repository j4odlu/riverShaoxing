import uuid

from fastapi import HTTPException
from sqlalchemy import true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.customers.models import Customer
from app.modules.organization.policy import customer_filter, employee_for, require
from app.modules.sales.models import FulfillmentTask, SalesOrder


def order_filter(
    session: Session, user: User, permission: str = "orders.read"
) -> ColumnElement[bool]:
    return col(SalesOrder.customer_id).in_(
        select(col(Customer.id)).where(customer_filter(session, user, permission))
    )


def accessible_order(
    session: Session,
    user: User,
    order_id: uuid.UUID,
    permission: str = "orders.read",
    lock: bool = False,
) -> SalesOrder:
    require(session, user, "orders.read")
    require(session, user, permission)
    query = select(SalesOrder).where(
        col(SalesOrder.id) == order_id,
        order_filter(session, user),
        order_filter(session, user, permission),
    )
    if lock:
        query = query.with_for_update()
    order = session.exec(query).first()
    if not order:
        raise HTTPException(404, "订单不存在或无访问权限")
    return order


def task_filter(session: Session, user: User) -> ColumnElement[bool]:
    if user.is_superuser:
        return true()
    employee = employee_for(session, user)
    if not employee:
        raise HTTPException(403, "未关联员工档案")
    return col(FulfillmentTask.department_id) == employee.department_id
