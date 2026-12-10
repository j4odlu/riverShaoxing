import uuid

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.customers.models import Customer
from app.modules.laboratory.models import LabExecution, LabReport, LabRequest
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.service_records.policy import customer_scope

STAFF_PERMISSIONS = {
    "lab.work",
    "lab.receive",
    "lab.assign",
    "lab.report",
    "lab.confirm",
    "lab.publish",
}
CLIENT_PERMISSIONS = {
    "lab.read",
    "lab.create",
    "lab.update",
    "lab.submit",
    "lab.cancel",
}


def internal_filter(
    session: Session, user: User, permission: str = "lab.read"
) -> ColumnElement[bool]:
    if user.is_superuser:
        return true()
    employee = employee_for(session, user)
    roles = roles_for(session, user)
    if (
        not employee
        or not employee.is_active
        or not any(set(r.permissions) & STAFF_PERMISSIONS for r in roles)
    ):
        return false()
    scopes = {r.customer_scope for r in roles if permission in r.permissions}
    staff_scopes = {
        r.customer_scope for r in roles if set(r.permissions) & STAFF_PERMISSIONS
    }

    def object_scope(values: set[str]) -> ColumnElement[bool]:
        if not values:
            return false()
        if "all" in values:
            return true()
        clauses = [col(LabRequest.assignee_id) == employee.id]
        if "department" in values:
            clauses.append(col(LabRequest.lab_department_id) == employee.department_id)
        return or_(*clauses)

    # Customer-side read/all cannot widen an own/dept laboratory duty role.
    return and_(object_scope(scopes), object_scope(staff_scopes))


def action_filter(session: Session, user: User, permission: str) -> ColumnElement[bool]:
    if permission not in CLIENT_PERMISSIONS:
        return internal_filter(session, user, permission)
    client = col(LabRequest.customer_id).in_(
        select(col(Customer.id)).where(customer_scope(session, user, permission))
    )
    if permission in ("lab.read", "lab.cancel"):
        return or_(client, internal_filter(session, user, permission))
    return client


def lab_filter(
    session: Session, user: User, permission: str = "lab.read"
) -> ColumnElement[bool]:
    return and_(
        action_filter(session, user, "lab.read"),
        action_filter(session, user, permission),
        or_(
            col(LabRequest.submitted_at).is_not(None),
            action_filter(session, user, "lab.update"),
        ),
    )


def lab_access(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    permission: str = "lab.read",
    lock: bool = False,
) -> LabRequest:
    require(session, user, "lab.read")
    require(session, user, permission)
    q = select(LabRequest).where(
        col(LabRequest.id) == object_id, lab_filter(session, user, permission)
    )
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    obj = session.exec(q).first()
    if not obj:
        raise HTTPException(404, "实验申请不存在或无访问权限")
    return obj


def internal_access(
    session: Session, user: User, obj: LabRequest, permission: str = "lab.read"
) -> None:
    require(session, user, permission)
    if not session.exec(
        select(LabRequest).where(
            col(LabRequest.id) == obj.id,
            lab_filter(session, user),
            internal_filter(session, user, permission),
        )
    ).first():
        raise HTTPException(404, "没有该实验内部资料/操作权限")


def report_filter(session: Session, user: User) -> ColumnElement[bool]:
    readable = select(col(LabRequest.id)).where(lab_filter(session, user))
    internal = select(col(LabRequest.id)).where(
        lab_filter(session, user), internal_filter(session, user)
    )
    return and_(
        col(LabReport.lab_id).in_(readable),
        or_(col(LabReport.status) == "published", col(LabReport.lab_id).in_(internal)),
    )


def report_access(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    permission: str = "lab.read",
    lock: bool = False,
) -> LabReport:
    require(session, user, "lab.read")
    require(session, user, permission)
    q = select(LabReport).where(
        col(LabReport.id) == object_id, report_filter(session, user)
    )
    if permission != "lab.read":
        q = q.where(
            col(LabReport.lab_id).in_(
                select(col(LabRequest.id)).where(
                    lab_filter(session, user),
                    internal_filter(session, user, permission),
                )
            )
        )
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    obj = session.exec(q).first()
    if not obj:
        raise HTTPException(404, "实验报告不存在、尚未发布或未授权")
    return obj


def execution_access(
    session: Session, user: User, object_id: uuid.UUID
) -> LabExecution:
    require(session, user, "lab.read")
    obj = session.get(LabExecution, object_id)
    if not obj:
        raise HTTPException(404, "实验执行记录不存在")
    request = lab_access(session, user, obj.lab_id)
    internal_access(session, user, request)
    return obj
