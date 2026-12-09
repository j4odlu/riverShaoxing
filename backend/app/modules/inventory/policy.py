import uuid

from fastapi import HTTPException
from sqlalchemy import false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.inventory.models import Warehouse
from app.modules.organization.policy import employee_for, require, roles_for


def warehouse_filter(
    session: Session, user: User, permission: str = "inventory.read"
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
        clauses.append(col(Warehouse.department_id) == employee.department_id)
    if "own" in scopes:
        clauses.append(col(Warehouse.manager_id) == employee.id)
    return or_(false(), *clauses)


def warehouse_access(
    session: Session,
    user: User,
    warehouse_id: uuid.UUID,
    permission: str = "inventory.read",
    lock: bool = False,
) -> Warehouse:
    require(session, user, permission)
    query = select(Warehouse).where(
        col(Warehouse.id) == warehouse_id, warehouse_filter(session, user, permission)
    )
    if lock:
        query = query.with_for_update()
    obj = session.exec(query).first()
    if not obj:
        raise HTTPException(404, "仓库不存在或无访问权限")
    return obj
