import uuid
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlmodel import col, select

from app import crud
from app.api.deps import CurrentUser, SessionDep
from app.core.security import get_password_hash
from app.models import User, UserCreate, UserPublic
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record
from app.modules.customers.models import Customer
from app.modules.organization import service
from app.modules.organization.models import (
    Department,
    DepartmentInput,
    Employee,
    EmployeeInput,
    EmployeeRole,
    Position,
    PositionInput,
    Role,
    RoleInput,
)
from app.modules.organization.policy import (
    customer_filter,
    employee_for,
    require,
    roles_for,
)

router = APIRouter(prefix="/enterprise", tags=["enterprise"])


class EmployeeView(EmployeeInput):
    id: uuid.UUID


class OrganizationView(BaseModel):
    departments: list[Department]
    positions: list[Position]
    roles: list[Role]
    employees: list[EmployeeView]
    users: list[UserPublic]


class ContextView(BaseModel):
    employee: Employee | None
    department: Department | None
    position: Position | None
    roles: list[str]
    permissions: list[str]
    is_admin: bool
    customer_count: int
    recent_customers: list[Customer]


@router.get("/context", response_model=ContextView)
def context(session: SessionDep, user: CurrentUser) -> dict[str, Any]:
    employee = employee_for(session, user)
    roles = roles_for(session, user)
    department = session.get(Department, employee.department_id) if employee else None
    position = (
        session.get(Position, employee.position_id)
        if employee and employee.position_id
        else None
    )
    customers = session.exec(
        select(Customer)
        .where(customer_filter(session, user))
        .order_by(col(Customer.created_at).desc())
        .limit(5)
    ).all()
    from sqlalchemy import func

    count = session.exec(
        select(func.count()).select_from(Customer).where(customer_filter(session, user))
    ).one()
    return {
        "employee": employee,
        "department": department,
        "position": position,
        "roles": [r.name for r in roles],
        "permissions": sorted({p for r in roles for p in r.permissions}),
        "is_admin": user.is_superuser,
        "customer_count": count,
        "recent_customers": customers,
    }


@router.get("/organization", response_model=OrganizationView)
def organization(session: SessionDep, user: CurrentUser) -> dict[str, Any]:
    require(session, user, "organization.manage")
    employees = []
    for employee in session.exec(select(Employee).order_by(col(Employee.name))).all():
        data = employee.model_dump(mode="json")
        data["role_ids"] = list(
            session.exec(
                select(col(EmployeeRole.role_id)).where(
                    col(EmployeeRole.employee_id) == employee.id
                )
            ).all()
        )
        employees.append(data)
    return {
        "departments": session.exec(
            select(Department).order_by(col(Department.name))
        ).all(),
        "positions": session.exec(select(Position).order_by(col(Position.name))).all(),
        "roles": session.exec(select(Role).order_by(col(Role.name))).all(),
        "employees": employees,
        "users": [
            UserPublic.model_validate(u) for u in session.exec(select(User)).all()
        ],
    }


@router.post("/departments", response_model=Department)
def create_department(
    data: DepartmentInput, session: SessionDep, user: CurrentUser
) -> Department:
    require(session, user, "organization.manage")
    return service.save_department(session, user, data)


@router.put("/departments/{object_id}", response_model=Department)
def update_department(
    object_id: uuid.UUID, data: DepartmentInput, session: SessionDep, user: CurrentUser
) -> Department:
    require(session, user, "organization.manage")
    return service.save_department(session, user, data, object_id)


@router.post("/positions", response_model=Position)
def create_position(
    data: PositionInput, session: SessionDep, user: CurrentUser
) -> Position:
    return save_position(None, data, session, user)


@router.put("/positions/{object_id}", response_model=Position)
def save_position(
    object_id: uuid.UUID | None,
    data: PositionInput,
    session: SessionDep,
    user: CurrentUser,
) -> Position:
    require(session, user, "organization.manage")
    from fastapi import HTTPException

    obj = session.get(Position, object_id) if object_id else Position(name=data.name)
    if not obj:
        raise HTTPException(404, "岗位不存在")
    before = obj.model_dump(mode="json") if object_id else {}
    obj.name = data.name
    session.add(obj)
    record(
        session,
        user,
        "position.save",
        "position",
        obj.id,
        obj.name,
        before,
        obj.model_dump(mode="json"),
    )
    service.commit(session)
    session.refresh(obj)
    return obj


@router.post("/roles", response_model=Role)
def create_role(data: RoleInput, session: SessionDep, user: CurrentUser) -> Role:
    require(session, user, "organization.manage")
    return service.save_role(session, user, data)


@router.put("/roles/{object_id}", response_model=Role)
def update_role(
    object_id: uuid.UUID, data: RoleInput, session: SessionDep, user: CurrentUser
) -> Role:
    require(session, user, "organization.manage")
    return service.save_role(session, user, data, object_id)


@router.post("/employees", response_model=Employee)
def create_employee(
    data: EmployeeInput, session: SessionDep, user: CurrentUser
) -> Employee:
    require(session, user, "organization.manage")
    return service.save_employee(session, user, data)


@router.put("/employees/{object_id}", response_model=Employee)
def update_employee(
    object_id: uuid.UUID, data: EmployeeInput, session: SessionDep, user: CurrentUser
) -> Employee:
    require(session, user, "organization.manage")
    return service.save_employee(session, user, data, object_id)


@router.post("/accounts", response_model=UserPublic)
def create_account(
    data: UserCreate, session: SessionDep, user: CurrentUser
) -> UserPublic:
    # Account elevation remains exclusively with existing template superusers.
    from fastapi import HTTPException

    if not user.is_superuser:
        raise HTTPException(403, "仅系统管理员可以创建登录账号")
    if data.is_superuser:
        raise HTTPException(422, "企业账号入口不能创建超级管理员")
    if crud.get_user_by_email(session=session, email=data.email):
        raise HTTPException(409, "账号已存在")
    account = User.model_validate(
        data,
        update={"hashed_password": get_password_hash(data.password)},
    )
    session.add(account)
    record(
        session,
        user,
        "account.create",
        "user",
        account.id,
        data.email,
        {},
        {"email": data.email, "full_name": data.full_name},
    )
    service.commit(session)
    session.refresh(account)
    return UserPublic.model_validate(account)


@router.get("/audit", response_model=list[AuditLog])
def audit(session: SessionDep, user: CurrentUser, offset: int = 0) -> list[AuditLog]:
    require(session, user, "audit.read")
    from sqlalchemy import or_

    from app.modules.laboratory.router import audit_filter as lab_audit_filter
    from app.modules.sales.models import SalesOrder
    from app.modules.sales.policy import order_filter

    visible_orders = select(col(SalesOrder.id)).where(
        order_filter(session, user), order_filter(session, user, "orders.price")
    )
    return list(
        session.exec(
            select(AuditLog)
            .where(audit_kind_filter(session, user))
            .where(stock_audit_filter(session, user))
            .where(shipping_audit_filter(session, user))
            .where(finance_audit_filter(session, user))
            .where(service_audit_filter(session, user))
            .where(feedback_audit_filter(session, user))
            .where(lab_audit_filter(session, user))
            .where(matter_audit_filter(session, user))
            .where(
                or_(
                    col(AuditLog.object_type) != "sales_order",
                    col(AuditLog.object_id).in_(visible_orders),
                )
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .offset(max(offset, 0))
            .limit(100)
        ).all()
    )


def stock_audit_filter(session: SessionDep, user: CurrentUser) -> Any:
    from sqlalchemy import or_

    from app.modules.inventory.models import StockDocument, Warehouse
    from app.modules.inventory.policy import warehouse_filter
    from app.modules.production.models import ProductionRecord, WorkOrder
    from app.modules.production.policy import work_filter

    works = select(col(WorkOrder.id)).where(work_filter(session, user))
    records = select(col(ProductionRecord.id)).where(
        col(ProductionRecord.work_order_id).in_(works)
    )
    warehouses = select(col(Warehouse.id)).where(warehouse_filter(session, user))
    documents = select(col(StockDocument.id)).where(
        col(StockDocument.warehouse_id).in_(warehouses)
    )
    return or_(
        col(AuditLog.object_type).notin_(
            ["stock_document", "warehouse", "work_order", "production_record"]
        ),
        col(AuditLog.object_id).in_(documents),
        col(AuditLog.object_id).in_(warehouses),
        col(AuditLog.object_id).in_(works),
        col(AuditLog.object_id).in_(records),
    )


def shipping_audit_filter(session: SessionDep, user: CurrentUser) -> Any:
    from sqlalchemy import or_

    from app.modules.sales.models import FulfillmentTask
    from app.modules.shipping.dispatch import task_condition
    from app.modules.shipping.dispatch_models import DispatchDeadline
    from app.modules.shipping.logistics_models import Tracking
    from app.modules.shipping.models import Shipment
    from app.modules.shipping.policy import shipment_filter

    deadlines = (
        select(col(DispatchDeadline.id))
        .join(FulfillmentTask, col(FulfillmentTask.id) == col(DispatchDeadline.task_id))
        .where(task_condition(session, user))
    )
    shipments = select(col(Shipment.id)).where(shipment_filter(session, user))
    logistics = select(col(Tracking.id)).where(col(Tracking.shipment_id).in_(shipments))
    return or_(
        col(AuditLog.object_type).notin_(
            ["shipment", "logistics", "dispatch_deadline"]
        ),
        col(AuditLog.object_id).in_(logistics),
        col(AuditLog.object_id).in_(deadlines),
        col(AuditLog.object_id).in_(shipments),
    )


def finance_audit_filter(session: SessionDep, user: CurrentUser) -> Any:
    from sqlalchemy import or_

    from app.modules.finance.models import Expense, FinancialBusiness, Payment
    from app.modules.finance.policy import (
        business_filter,
        expense_filter,
        payment_filter,
    )

    businesses = select(col(FinancialBusiness.id)).where(business_filter(session, user))
    expenses = select(col(Expense.id)).where(expense_filter(session, user))
    payments = select(col(Payment.id)).where(payment_filter(session, user))
    return or_(
        col(AuditLog.object_type).notin_(["finance_business", "expense", "payment"]),
        col(AuditLog.object_id).in_(businesses),
        col(AuditLog.object_id).in_(expenses),
        col(AuditLog.object_id).in_(payments),
    )


def service_audit_filter(session: SessionDep, user: CurrentUser) -> Any:
    from sqlalchemy import and_, or_

    from app.modules.service_records.models import ServiceRecord, ServiceSupplement
    from app.modules.service_records.policy import service_filter

    records = select(col(ServiceRecord.id)).where(service_filter(session, user))
    supplements = select(col(ServiceSupplement.id)).where(
        col(ServiceSupplement.service_id).in_(records)
    )
    editable = select(col(ServiceRecord.id)).where(
        service_filter(session, user, "services.update")
    )
    return or_(
        col(AuditLog.object_type).notin_(["service_record", "service_supplement"]),
        and_(
            col(AuditLog.object_id).in_(records),
            or_(
                col(AuditLog.action) != "service.save",
                col(AuditLog.object_id).in_(editable),
            ),
        ),
        col(AuditLog.object_id).in_(supplements),
    )


def feedback_audit_filter(session: SessionDep, user: CurrentUser) -> Any:
    from sqlalchemy import and_, or_

    from app.modules.feedback.models import BusinessFeedback
    from app.modules.feedback.policy import feedback_filter

    readable = select(col(BusinessFeedback.id)).where(feedback_filter(session, user))
    editable = select(col(BusinessFeedback.id)).where(
        feedback_filter(session, user, "feedback.update")
    )
    return or_(
        col(AuditLog.object_type) != "feedback",
        and_(
            col(AuditLog.object_id).in_(readable),
            or_(
                col(AuditLog.action) != "feedback.save",
                col(AuditLog.object_id).in_(editable),
            ),
        ),
    )


def matter_audit_filter(session: SessionDep, user: CurrentUser) -> Any:
    from sqlalchemy import and_, or_

    from app.modules.matters.models import DepartmentMatter
    from app.modules.matters.policy import matter_filter

    readable = select(col(DepartmentMatter.id)).where(matter_filter(session, user))
    editable = select(col(DepartmentMatter.id)).where(
        matter_filter(session, user, "matters.update")
    )
    return or_(
        col(AuditLog.object_type) != "matter",
        and_(
            col(AuditLog.object_id).in_(readable),
            or_(
                col(AuditLog.action) != "matter.save",
                col(AuditLog.object_id).in_(editable),
            ),
        ),
    )


def audit_kind_filter(session: SessionDep, user: CurrentUser) -> Any:
    """Only explicitly scoped business roots are visible; new kinds default deny."""
    from sqlalchemy import and_, or_, true

    from app.modules.customers.models import Customer
    from app.modules.organization.policy import customer_filter, roles_for
    from app.modules.sales.models import FulfillmentTask
    from app.modules.sales.policy import task_filter

    if user.is_superuser:
        return true()
    permissions = {p for r in roles_for(session, user) for p in r.permissions}
    scoped = {
        "sales_order",
        "stock_document",
        "warehouse",
        "work_order",
        "production_record",
        "shipment",
        "logistics",
        "dispatch_deadline",
        "finance_business",
        "expense",
        "payment",
        "service_record",
        "service_supplement",
        "feedback",
        "lab_request",
        "lab_execution",
        "lab_report",
        "matter",
    }
    clauses = [
        col(AuditLog.object_type).in_(scoped),
        and_(
            col(AuditLog.object_type) == "customer",
            col(AuditLog.object_id).in_(
                select(col(Customer.id)).where(customer_filter(session, user))
            ),
        ),
    ]
    if "tasks.read" in permissions:
        clauses.append(
            and_(
                col(AuditLog.object_type) == "fulfillment_task",
                col(AuditLog.object_id).in_(
                    select(col(FulfillmentTask.id)).where(task_filter(session, user))
                ),
            )
        )
    if "catalog.read" in permissions:
        clauses.append(
            col(AuditLog.object_type).in_(
                {"catalog_item", "item_category", "unit_of_measure"}
            )
        )
    if "organization.manage" in permissions:
        clauses.append(
            col(AuditLog.object_type).in_(
                {
                    "department",
                    "position",
                    "employee",
                    "role",
                    "user",
                    "order_routing",
                    "service_routing",
                    "matter_routing",
                }
            )
        )
    return or_(*clauses)
