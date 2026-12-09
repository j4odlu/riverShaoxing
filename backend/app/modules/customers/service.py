import uuid

from fastapi import HTTPException
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.customers.models import (
    Customer,
    CustomerAssignment,
    CustomerInput,
    CustomerUpdate,
)
from app.modules.organization.models import Employee
from app.modules.organization.policy import (
    customer_filter,
    employee_for,
    require,
    require_new_customer_scope,
)
from app.modules.organization.service import commit


def accessible(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    permission: str = "customers.read",
    lock: bool = False,
) -> Customer:
    require(session, user, permission)
    query = select(Customer).where(
        col(Customer.id) == object_id, customer_filter(session, user, permission)
    )
    if lock:
        query = query.with_for_update()
    customer = session.exec(query).first()
    if not customer:
        raise HTTPException(404, "客户不存在或无访问权限")
    return customer


def save(
    session: Session,
    user: User,
    data: CustomerInput,
    object_id: uuid.UUID | None = None,
) -> Customer:
    require(session, user, "customers.update" if object_id else "customers.create")
    if not object_id:
        require_new_customer_scope(session, user, data.sales_employee_id)
    customer = (
        accessible(session, user, object_id, "customers.update", lock=True)
        if object_id
        else None
    )
    if (
        customer
        and isinstance(data, CustomerUpdate)
        and customer.version != data.version
    ):
        raise HTTPException(409, "客户已被修改，请刷新后重试")
    before = customer.model_dump(mode="json") if customer else {}
    changed_owner = not customer or (
        customer.sales_employee_id,
        customer.technical_employee_id,
    ) != (data.sales_employee_id, data.technical_employee_id)
    employee = employee_for(session, user)
    if changed_owner:
        if customer:
            accessible(session, user, customer.id, "customers.assign")
        if customer or not employee or data.sales_employee_id != employee.id:
            require(session, user, "customers.assign")
        for employee_id in (data.sales_employee_id, data.technical_employee_id):
            owner = session.get(Employee, employee_id)
            if not owner or not owner.is_active:
                raise HTTPException(422, "负责人不存在或已停用")
    values = data.model_dump(exclude={"version"})
    values["code"] = data.code.upper()
    now = get_datetime_utc()
    if customer:
        customer.sqlmodel_update(values)
        customer.updated_at = now
        customer.version += 1
    else:
        customer = Customer(**values, created_by=user.id)
    session.add(customer)
    # Flush inside the commit handler's integrity boundary.
    from sqlalchemy.exc import IntegrityError

    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "客户编号已存在")
    if changed_owner:
        previous = session.exec(
            select(CustomerAssignment).where(
                col(CustomerAssignment.customer_id) == customer.id,
                col(CustomerAssignment.ended_at).is_(None),
            )
        ).all()
        for row in previous:
            row.ended_at = now
            session.add(row)
        session.add(
            CustomerAssignment(
                customer_id=customer.id,
                sales_employee_id=customer.sales_employee_id,
                technical_employee_id=customer.technical_employee_id,
                changed_by=user.id,
                started_at=now,
            )
        )
    record(
        session,
        user,
        "customer.assign"
        if object_id and changed_owner
        else "customer.update"
        if object_id
        else "customer.create",
        "customer",
        customer.id,
        customer.code,
        before,
        customer.model_dump(mode="json"),
    )
    commit(session)
    session.refresh(customer)
    return customer
