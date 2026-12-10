import uuid
from typing import cast

from fastapi import HTTPException
from sqlalchemy import false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.customers.models import Customer, CustomerGrant
from app.modules.organization.models import Employee, EmployeeRole, Role


def employee_for(session: Session, user: User) -> Employee | None:
    cache = session.info.get("business_read_context")
    if cache is not None and user.id in cache["employees"]:
        return cast(Employee | None, cache["employees"][user.id])
    obj = session.exec(select(Employee).where(col(Employee.user_id) == user.id)).first()
    if cache is not None:
        cache["employees"][user.id] = obj
    return obj


def roles_for(session: Session, user: User) -> list[Role]:
    employee = employee_for(session, user)
    if not employee or not employee.is_active:
        return []
    cache = session.info.get("business_read_context")
    if cache is not None and user.id in cache["roles"]:
        return cast(list[Role], cache["roles"][user.id])
    result = list(
        session.exec(
            select(Role)
            .join(EmployeeRole)
            .where(col(EmployeeRole.employee_id) == employee.id)
        ).all()
    )
    if cache is not None:
        cache["roles"][user.id] = result
    return result


def require(session: Session, user: User, permission: str) -> None:
    if user.is_superuser:
        return
    if not any(permission in r.permissions for r in roles_for(session, user)):
        raise HTTPException(403, "没有此操作权限")


def require_new_customer_scope(
    session: Session, user: User, sales_employee_id: uuid.UUID
) -> None:
    if user.is_superuser:
        return
    employee = employee_for(session, user)
    sales = session.get(Employee, sales_employee_id)
    if employee and sales:
        scopes = {
            r.customer_scope
            for r in roles_for(session, user)
            if "customers.create" in r.permissions
        }
        if (
            "all" in scopes
            or ("own" in scopes and sales.id == employee.id)
            or (
                "department" in scopes and sales.department_id == employee.department_id
            )
        ):
            return
    raise HTTPException(403, "新建客户超出授权数据范围")


def customer_filter(
    session: Session, user: User, permission: str = "customers.read"
) -> ColumnElement[bool]:
    if user.is_superuser:
        return true()
    employee = employee_for(session, user)
    if not employee or not employee.is_active:
        return false()
    scopes = {
        r.customer_scope
        for r in roles_for(session, user)
        if permission in r.permissions
    }
    if not scopes:
        return false()
    if "all" in scopes:
        return true()
    clauses = []
    if "own" in scopes:
        clauses.append(
            or_(
                col(Customer.sales_employee_id) == employee.id,
                col(Customer.technical_employee_id) == employee.id,
            )
        )
    if "department" in scopes:
        colleagues = select(col(Employee.id)).where(
            col(Employee.department_id) == employee.department_id
        )
        clauses.append(col(Customer.sales_employee_id).in_(colleagues))
    grants = select(col(CustomerGrant.customer_id)).where(
        col(CustomerGrant.employee_id) == employee.id
    )
    if permission not in (
        "customers.read",
        "services.read",
        "feedback.read",
        "lab.read",
        "orders.read",
        "orders.price",
        "shipments.read",
        "dispatch.read",
        "finance.read",
        "finance.export",
    ):
        grants = grants.where(col(CustomerGrant.access) == "update")
    clauses.append(col(Customer.id).in_(grants))
    return or_(*clauses)
