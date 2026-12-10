import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem
from app.modules.customers.models import Customer
from app.modules.feedback import service
from app.modules.feedback.models import (
    BusinessFeedback,
    FeedbackAction,
    FeedbackCreate,
    FeedbackHistory,
    FeedbackUpdate,
    RoutingInput,
    ServiceRouting,
)
from app.modules.feedback.policy import feedback_access, feedback_filter
from app.modules.organization.models import Department, Employee
from app.modules.organization.policy import require, roles_for
from app.modules.sales.models import FulfillmentTask
from app.modules.service_records.models import ServiceRecord
from app.modules.service_records.policy import customer_scope, service_filter
from app.modules.service_records.router import (
    CustomerOption,
    OrderOption,
)

router = APIRouter(prefix="/feedback", tags=["feedback"])


class PersonOption(BaseModel):
    id: uuid.UUID
    name: str
    department_id: uuid.UUID


class FeedbackOptions(BaseModel):
    customers: list[CustomerOption]
    products: list[CustomerOption]
    orders: list[OrderOption]
    services: list[OrderOption]
    departments: list[CustomerOption]
    people: list[PersonOption]


class FeedbackHistoryView(FeedbackHistory):
    actor_name: str
    department_name: str
    assignee_name: str


class FeedbackView(BaseModel):
    id: uuid.UUID
    code: str
    customer_id: uuid.UUID
    customer_code: str
    customer_name: str
    creator_id: uuid.UUID
    creator_name: str
    category: str
    title: str
    description: str
    urgency: str
    products: list[dict[str, Any]]
    order_id: uuid.UUID | None
    service_id: uuid.UUID | None
    department_id: uuid.UUID | None
    department_name: str
    assignee_id: uuid.UUID | None
    assignee_name: str
    office_department_id: uuid.UUID | None
    status: str
    result: str
    version: int
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    completed_at: datetime | None
    history: list[FeedbackHistoryView]
    task_id: uuid.UUID | None
    task_status: str


class FeedbackPage(BaseModel):
    data: list[FeedbackView]
    count: int


def person_name(session: SessionDep, object_id: uuid.UUID | None) -> str:
    person = session.get(Employee, object_id) if object_id else None
    return person.name if person else ""


def department_name(session: SessionDep, object_id: uuid.UUID | None) -> str:
    department = session.get(Department, object_id) if object_id else None
    return department.name if department else ""


def view(session: SessionDep, obj: BusinessFeedback) -> FeedbackView:
    author = session.get(Employee, obj.creator_id)
    department = (
        session.get(Department, obj.department_id) if obj.department_id else None
    )
    assignee = session.get(Employee, obj.assignee_id) if obj.assignee_id else None
    task = session.exec(
        select(FulfillmentTask).where(
            col(FulfillmentTask.kind) == "feedback",
            col(FulfillmentTask.source_id) == obj.id,
        )
    ).first()
    return FeedbackView(
        **obj.model_dump(exclude={"created_by", "request_id", "request_hash"}),
        creator_name=author.name if author else "历史员工",
        department_name=department.name if department else "",
        assignee_name=assignee.name if assignee else "",
        history=[
            FeedbackHistoryView(
                **h.model_dump(),
                actor_name=person_name(session, h.actor_id),
                department_name=department_name(session, h.department_id),
                assignee_name=person_name(session, h.assignee_id),
            )
            for h in session.exec(
                select(FeedbackHistory)
                .where(col(FeedbackHistory.feedback_id) == obj.id)
                .order_by(col(FeedbackHistory.sequence))
            ).all()
        ],
        task_id=task.id if task else None,
        task_status=task.status if task else "",
    )


@router.get("/routing", response_model=ServiceRouting | None)
def routing(session: SessionDep, user: CurrentUser) -> ServiceRouting | None:
    require(session, user, "organization.manage")
    return session.get(ServiceRouting, 1)


@router.put("/routing", response_model=ServiceRouting)
def save_routing(
    data: RoutingInput, session: SessionDep, user: CurrentUser
) -> ServiceRouting:
    require(session, user, "organization.manage")
    if not session.get(Department, data.office_department_id):
        raise HTTPException(422, "接收部门不存在")
    if data.lab_department_id and not session.get(Department, data.lab_department_id):
        raise HTTPException(422, "实验室接收部门不存在")
    obj = session.get(ServiceRouting, 1)
    before = obj.model_dump(mode="json") if obj else {}
    if obj:
        obj.office_department_id = data.office_department_id
        if "lab_department_id" in data.model_fields_set:
            obj.lab_department_id = data.lab_department_id
    else:
        obj = ServiceRouting(**data.model_dump())
    session.add(obj)
    record(
        session,
        user,
        "feedback.routing",
        "service_routing",
        data.office_department_id,
        "反馈接收部门",
        before,
        obj.model_dump(mode="json"),
    )
    service.commit(session)
    session.refresh(obj)
    return obj


@router.get("/options", response_model=FeedbackOptions)
def options(
    session: SessionDep,
    user: CurrentUser,
    customer_id: uuid.UUID | None = None,
    for_create: bool = False,
) -> FeedbackOptions:
    require(session, user, "feedback.read")
    if for_create:
        require(session, user, "feedback.create")
    related_customers = select(col(BusinessFeedback.customer_id)).where(
        feedback_filter(session, user)
    )
    clauses = [
        customer_scope(session, user, "feedback.read")
        if for_create
        else or_(
            customer_scope(session, user, "feedback.read"),
            col(Customer.id).in_(related_customers),
        )
    ]
    if for_create:
        clauses.extend(
            [
                customer_scope(session, user, "feedback.create"),
                col(Customer.is_active).is_(True),
            ]
        )
    customers = session.exec(select(Customer).where(*clauses).limit(100)).all()
    allowed = [c.id for c in customers]
    services = (
        session.exec(
            select(ServiceRecord)
            .where(
                col(ServiceRecord.customer_id) == customer_id,
                col(ServiceRecord.customer_id).in_(allowed),
                col(ServiceRecord.status) == "submitted",
                service_filter(session, user),
            )
            .limit(100)
        ).all()
        if customer_id
        else []
    )
    from app.modules.sales.models import SalesOrder

    orders = (
        session.exec(
            select(SalesOrder)
            .where(
                col(SalesOrder.customer_id) == customer_id,
                col(SalesOrder.customer_id).in_(
                    select(col(Customer.id)).where(
                        customer_scope(session, user, "feedback.read")
                    )
                ),
                col(SalesOrder.status) != "draft",
            )
            .limit(100)
        ).all()
        if customer_id
        else []
    )
    can_assign = user.is_superuser or any(
        "feedback.assign" in r.permissions for r in roles_for(session, user)
    )
    departments = session.exec(select(Department)).all() if can_assign else []
    people = (
        session.exec(select(Employee).where(col(Employee.is_active).is_(True))).all()
        if can_assign
        else []
    )
    catalog_allowed = user.is_superuser or any(
        "catalog.read" in r.permissions for r in roles_for(session, user)
    )
    product_ids = (
        {
            uuid.UUID(p["id"])
            for feedback in session.exec(
                select(BusinessFeedback).where(feedback_filter(session, user))
            ).all()
            for p in feedback.products
        }
        if not catalog_allowed
        else set()
    )
    products = session.exec(
        select(CatalogItem)
        .where(
            col(CatalogItem.is_active).is_(True),
            col(CatalogItem.id).in_(product_ids) if not catalog_allowed else true(),
        )
        .limit(100)
    ).all()
    return FeedbackOptions(
        customers=[
            CustomerOption(id=c.id, code=c.code, name=c.name) for c in customers
        ],
        products=[CustomerOption(id=p.id, code=p.code, name=p.name) for p in products],
        orders=[OrderOption(id=o.id, code=o.code) for o in orders],
        services=[OrderOption(id=s.id, code=s.code) for s in services],
        departments=[
            CustomerOption(id=d.id, code="", name=d.name) for d in departments
        ],
        people=[
            PersonOption(id=p.id, name=p.name, department_id=p.department_id)
            for p in people
        ],
    )


@router.get("/", response_model=FeedbackPage)
def records(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    category: str | None = None,
    status: str | None = None,
    customer_id: uuid.UUID | None = None,
    service_id: uuid.UUID | None = None,
    order_id: uuid.UUID | None = None,
    item_id: uuid.UUID | None = None,
    mine: bool = False,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> FeedbackPage:
    require(session, user, "feedback.read")
    clauses = [feedback_filter(session, user)]
    if search:
        term = "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
        clauses.append(
            or_(
                col(BusinessFeedback.code).ilike(term),
                col(BusinessFeedback.title).ilike(term),
                col(BusinessFeedback.customer_name).ilike(term),
            )
        )
    for key, value in (
        ("category", category),
        ("status", status),
        ("customer_id", customer_id),
        ("service_id", service_id),
        ("order_id", order_id),
    ):
        if value:
            clauses.append(getattr(BusinessFeedback, key) == value)
    if item_id:
        from sqlalchemy import cast
        from sqlalchemy.dialects.postgresql import JSONB

        clauses.append(
            cast(BusinessFeedback.products, JSONB).contains([{"id": str(item_id)}])
        )
    if mine:
        from app.modules.organization.policy import employee_for

        employee = employee_for(session, user)
        if not employee:
            raise HTTPException(403, "请关联员工")
        clauses.append(
            or_(
                col(BusinessFeedback.assignee_id) == employee.id,
                col(BusinessFeedback.office_department_id) == employee.department_id,
            )
        )
    count = session.exec(
        select(func.count()).select_from(BusinessFeedback).where(*clauses)
    ).one()
    rows = session.exec(
        select(BusinessFeedback)
        .where(*clauses)
        .order_by(col(BusinessFeedback.created_at).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return FeedbackPage(data=[view(session, o) for o in rows], count=count)


@router.post("/", response_model=FeedbackView)
def create_feedback(
    data: FeedbackCreate, session: SessionDep, user: CurrentUser
) -> FeedbackView:
    return view(session, service.save_feedback(session, user, data))


@router.get("/{object_id}", response_model=FeedbackView)
def detail(
    object_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> FeedbackView:
    return view(session, feedback_access(session, user, object_id))


@router.put("/{object_id}", response_model=FeedbackView)
def update_feedback(
    object_id: uuid.UUID, data: FeedbackUpdate, session: SessionDep, user: CurrentUser
) -> FeedbackView:
    return view(session, service.save_feedback(session, user, data, object_id))


@router.post("/{object_id}/{action}", response_model=FeedbackView)
def action(
    object_id: uuid.UUID,
    action: Literal[
        "submit",
        "cancel",
        "receive",
        "assign",
        "start",
        "progress",
        "resolve",
        "close",
        "return",
    ],
    data: FeedbackAction,
    session: SessionDep,
    user: CurrentUser,
) -> FeedbackView:
    return view(session, service.act(session, user, object_id, action, data))


@router.get("/{object_id}/audit", response_model=list[AuditLog])
def audit(
    object_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    feedback_access(session, user, object_id)
    editable = session.exec(
        select(BusinessFeedback).where(
            col(BusinessFeedback.id) == object_id,
            feedback_filter(session, user, "feedback.update"),
        )
    ).first()
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_type) == "feedback",
                col(AuditLog.object_id) == object_id,
                true() if editable else col(AuditLog.action) != "feedback.save",
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )
