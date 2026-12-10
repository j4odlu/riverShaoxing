import uuid

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.matters.models import DepartmentMatter
from app.modules.organization.policy import employee_for, require, roles_for


def action_filter(session: Session, user: User, permission: str) -> ColumnElement[bool]:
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
    if permission in ("matters.create", "matters.update", "matters.submit"):
        return col(DepartmentMatter.creator_id) == employee.id
    if "all" in scopes:
        return true()
    clauses = []
    if permission == "matters.read":
        clauses.append(col(DepartmentMatter.creator_id) == employee.id)
    clauses.append(col(DepartmentMatter.assignee_id) == employee.id)
    if "department" in scopes:
        clauses.append(col(DepartmentMatter.department_id) == employee.department_id)
    return or_(*clauses)


def matter_filter(
    session: Session, user: User, permission: str = "matters.read"
) -> ColumnElement[bool]:
    return and_(
        action_filter(session, user, "matters.read"),
        action_filter(session, user, permission),
        or_(
            col(DepartmentMatter.submitted_at).is_not(None),
            action_filter(session, user, "matters.update"),
        ),
    )


def matter_access(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    permission: str = "matters.read",
    lock: bool = False,
) -> DepartmentMatter:
    require(session, user, "matters.read")
    require(session, user, permission)
    q = select(DepartmentMatter).where(
        col(DepartmentMatter.id) == object_id, matter_filter(session, user, permission)
    )
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    obj = session.exec(q).first()
    if not obj:
        raise HTTPException(404, "事项不存在或无访问权限")
    return obj
