import uuid

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.finance.models import Expense, FinancialBusiness, Payment
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.sales.models import SalesOrder
from app.modules.sales.policy import order_filter


def business_filter(
    session: Session, user: User, permission: str = "finance.read"
) -> ColumnElement[bool]:
    orders = select(col(SalesOrder.id)).where(order_filter(session, user, permission))
    return col(FinancialBusiness.order_id).in_(orders)


def expense_filter(
    session: Session, user: User, permission: str = "expenses.read"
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
    return or_(
        false(),
        col(Expense.handler_id) == employee.id if "own" in scopes else false(),
        col(Expense.department_id) == employee.department_id
        if "department" in scopes
        else false(),
    )


def business_access(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    permission: str = "finance.read",
    lock: bool = False,
) -> FinancialBusiness:
    require(session, user, "finance.read")
    require(session, user, permission)
    q = select(FinancialBusiness).where(
        col(FinancialBusiness.id) == object_id,
        business_filter(session, user),
        business_filter(session, user, permission),
    )
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    obj = session.exec(q).first()
    if not obj:
        raise HTTPException(404, "财务业务不存在或无授权")
    return obj


def expense_access(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    permission: str = "expenses.read",
    lock: bool = False,
) -> Expense:
    require(session, user, "expenses.read")
    require(session, user, permission)
    q = select(Expense).where(
        col(Expense.id) == object_id,
        expense_filter(session, user),
        expense_filter(session, user, permission),
    )
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    obj = session.exec(q).first()
    if not obj:
        raise HTTPException(404, "费用不存在或无授权")
    return obj


def payment_filter(
    session: Session, user: User, permission: str = "finance.read"
) -> ColumnElement[bool]:
    if not user.is_superuser and not any(
        "finance.read" in role.permissions for role in roles_for(session, user)
    ):
        return false()
    business = select(col(FinancialBusiness.id)).where(
        business_filter(session, user), business_filter(session, user, permission)
    )
    expenses = select(col(Expense.id)).where(
        expense_filter(session, user),
        expense_filter(session, user, "finance.read"),
        expense_filter(session, user, permission),
    )
    return or_(
        and_(
            col(Payment.business_id).is_not(None),
            col(Payment.business_id).in_(business),
        ),
        and_(
            col(Payment.expense_id).is_not(None), col(Payment.expense_id).in_(expenses)
        ),
    )
