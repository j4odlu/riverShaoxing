import uuid

from fastapi import HTTPException
from sqlalchemy import and_, or_
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.customers.models import Customer
from app.modules.organization.models import Employee
from app.modules.organization.policy import (
    customer_filter,
    employee_for,
    require,
    roles_for,
)
from app.modules.service_records.models import ServiceRecord


def customer_scope(
    session: Session, user: User, permission: str
) -> ColumnElement[bool]:
    base = customer_filter(session, user, permission)
    employee = employee_for(session, user)
    if employee and any(
        permission in r.permissions and r.customer_scope == "department"
        for r in roles_for(session, user)
    ):
        colleagues = select(col(Employee.id)).where(
            col(Employee.department_id) == employee.department_id
        )
        return or_(base, col(Customer.technical_employee_id).in_(colleagues))
    return base


def service_filter(
    session: Session, user: User, permission: str = "services.read"
) -> ColumnElement[bool]:
    readable = select(col(Customer.id)).where(
        customer_scope(session, user, "services.read")
    )
    actionable = select(col(Customer.id)).where(
        customer_scope(session, user, permission)
    )
    editable = select(col(Customer.id)).where(
        customer_scope(session, user, "services.update")
    )
    return and_(
        col(ServiceRecord.customer_id).in_(readable),
        col(ServiceRecord.customer_id).in_(actionable),
        or_(
            col(ServiceRecord.status) == "submitted",
            col(ServiceRecord.customer_id).in_(editable),
        ),
    )


def service_access(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    permission: str = "services.read",
    lock: bool = False,
) -> ServiceRecord:
    require(session, user, "services.read")
    require(session, user, permission)
    q = select(ServiceRecord).where(
        col(ServiceRecord.id) == object_id, service_filter(session, user, permission)
    )
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    obj = session.exec(q).first()
    if not obj:
        raise HTTPException(404, "服务记录不存在或当前无访问权")
    return obj
