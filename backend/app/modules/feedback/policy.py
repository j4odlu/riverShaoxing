import uuid

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.customers.models import Customer
from app.modules.feedback.models import BusinessFeedback
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.service_records.policy import customer_scope

OFFICE_ACTIONS = {"feedback.receive", "feedback.assign", "feedback.close"}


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
    if permission in OFFICE_ACTIONS:
        if "all" in scopes:
            return true()
        if "department" in scopes:
            return col(BusinessFeedback.office_department_id) == employee.department_id
        return false()
    if permission == "feedback.work":
        if "all" in scopes:
            return true()
        clauses = [col(BusinessFeedback.assignee_id) == employee.id]
        if "department" in scopes:
            clauses.append(
                col(BusinessFeedback.department_id) == employee.department_id
            )
        return or_(*clauses)
    clients = col(BusinessFeedback.customer_id).in_(
        select(col(Customer.id)).where(customer_scope(session, user, permission))
    )
    if permission != "feedback.read":
        return clients
    office = (
        col(BusinessFeedback.office_department_id) == employee.department_id
        if "department" in scopes
        else false()
    )
    assigned = col(BusinessFeedback.assignee_id) == employee.id
    return or_(clients, office, assigned)


def feedback_filter(
    session: Session, user: User, permission: str = "feedback.read"
) -> ColumnElement[bool]:
    return and_(
        action_filter(session, user, "feedback.read"),
        action_filter(session, user, permission),
        or_(
            col(BusinessFeedback.submitted_at).is_not(None),
            action_filter(session, user, "feedback.update"),
        ),
    )


def feedback_access(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    permission: str = "feedback.read",
    lock: bool = False,
) -> BusinessFeedback:
    require(session, user, "feedback.read")
    require(session, user, permission)
    q = select(BusinessFeedback).where(
        col(BusinessFeedback.id) == object_id,
        feedback_filter(session, user, permission),
    )
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    obj = session.exec(q).first()
    if not obj:
        raise HTTPException(404, "反馈不存在或无访问权限")
    return obj
