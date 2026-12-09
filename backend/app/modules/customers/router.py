import uuid
from typing import Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record
from app.modules.customers import service
from app.modules.customers.models import (
    Customer,
    CustomerAssignment,
    CustomerGrant,
    CustomerInput,
    CustomerUpdate,
)
from app.modules.organization.models import Employee
from app.modules.organization.policy import customer_filter, require
from app.modules.organization.service import commit

router = APIRouter(prefix="/customers", tags=["customers"])


class CustomerPage(BaseModel):
    data: list[Customer]
    count: int


@router.get("/", response_model=CustomerPage)
def list_customers(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=200),
    category: str | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> CustomerPage:
    require(session, user, "customers.read")
    conditions = [customer_filter(session, user)]
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        conditions.append(
            or_(
                col(Customer.name).ilike(pattern),
                col(Customer.code).ilike(pattern),
                col(Customer.contact_name).ilike(pattern),
            )
        )
    if category:
        conditions.append(col(Customer.category) == category)
    count = session.exec(
        select(func.count()).select_from(Customer).where(*conditions)
    ).one()
    rows = session.exec(
        select(Customer)
        .where(*conditions)
        .order_by(col(Customer.created_at).desc(), col(Customer.id))
        .offset(offset)
        .limit(limit)
    ).all()
    return CustomerPage(data=list(rows), count=count)


class OwnerView(BaseModel):
    id: uuid.UUID
    name: str
    user_id: uuid.UUID | None
    is_active: bool


@router.get("/owners", response_model=list[OwnerView])
def owners(session: SessionDep, user: CurrentUser) -> list[dict[str, Any]]:
    require(session, user, "customers.read")
    return [
        {"id": e.id, "name": e.name, "user_id": e.user_id, "is_active": e.is_active}
        for e in session.exec(select(Employee).order_by(col(Employee.name))).all()
    ]


@router.post("/", response_model=Customer)
def create_customer(
    data: CustomerInput, session: SessionDep, user: CurrentUser
) -> Customer:
    return service.save(session, user, data)


@router.get("/{object_id}", response_model=Customer)
def detail(object_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> Customer:
    return service.accessible(session, user, object_id)


@router.put("/{object_id}", response_model=Customer)
def update_customer(
    object_id: uuid.UUID, data: CustomerUpdate, session: SessionDep, user: CurrentUser
) -> Customer:
    return service.save(session, user, data, object_id)


@router.get("/{object_id}/history", response_model=list[CustomerAssignment])
def history(
    object_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[CustomerAssignment]:
    service.accessible(session, user, object_id)
    return list(
        session.exec(
            select(CustomerAssignment)
            .where(col(CustomerAssignment.customer_id) == object_id)
            .order_by(col(CustomerAssignment.started_at))
        ).all()
    )


@router.get("/{object_id}/audit", response_model=list[AuditLog])
def customer_audit(
    object_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    service.accessible(session, user, object_id)
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_type) == "customer",
                col(AuditLog.object_id) == object_id,
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )


class GrantInput(BaseModel):
    employee_id: uuid.UUID
    access: Literal["read", "update"] = "read"


@router.get("/{object_id}/grants", response_model=list[CustomerGrant])
def grants(
    object_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[CustomerGrant]:
    require(session, user, "organization.manage")
    service.accessible(session, user, object_id)
    return list(
        session.exec(
            select(CustomerGrant).where(col(CustomerGrant.customer_id) == object_id)
        ).all()
    )


@router.put("/{object_id}/grants", response_model=CustomerGrant)
def grant(
    object_id: uuid.UUID, data: GrantInput, session: SessionDep, user: CurrentUser
) -> CustomerGrant:
    require(session, user, "organization.manage")
    customer = service.accessible(session, user, object_id)
    from fastapi import HTTPException

    employee = session.get(Employee, data.employee_id)
    if not employee or not employee.is_active:
        raise HTTPException(422, "员工不存在或已停用")
    obj = session.get(CustomerGrant, (object_id, data.employee_id))
    before = obj.model_dump(mode="json") if obj else {}
    if not obj:
        obj = CustomerGrant(customer_id=object_id, employee_id=data.employee_id)
    obj.access = data.access
    session.add(obj)
    record(
        session,
        user,
        "customer.grant",
        "customer",
        object_id,
        customer.code,
        before,
        obj.model_dump(mode="json"),
        context={"employee_id": str(data.employee_id)},
    )
    commit(session)
    return obj


@router.delete("/{object_id}/grants/{employee_id}")
def revoke(
    object_id: uuid.UUID, employee_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> dict[str, Any]:
    require(session, user, "organization.manage")
    customer = service.accessible(session, user, object_id)
    obj = session.get(CustomerGrant, (object_id, employee_id))
    if obj:
        record(
            session,
            user,
            "customer.revoke",
            "customer",
            object_id,
            customer.code,
            obj.model_dump(mode="json"),
            {"access": None},
            context={"employee_id": str(employee_id)},
        )
        session.delete(obj)
        commit(session)
    return {"message": "已撤销授权"}
