import uuid
from datetime import date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import and_, false, func, literal, or_, select, union_all
from sqlmodel import col

from app.api.deps import CurrentUser, SessionDep
from app.models import get_datetime_utc
from app.modules.organization.policy import employee_for
from app.modules.organization.read_context import read_context
from app.modules.sales.models import SalesOrder
from app.modules.service_records.notifications import notice_filter
from app.modules.shipping.dispatch import NoticeView, visible_orders
from app.modules.shipping.dispatch_models import InboxNotice
from app.modules.workbench.queries import LABELS, sources

router = APIRouter(prefix="/workbench", tags=["workbench"])
Domain = Literal[
    "customers",
    "catalog",
    "orders",
    "production",
    "stock",
    "shipments",
    "logistics",
    "finance",
    "expenses",
    "services",
    "feedback",
    "lab_requests",
    "lab_reports",
    "matters",
    "department_tasks",
    "dispatch",
]


class BusinessEntry(BaseModel):
    domain: str
    id: uuid.UUID
    code: str
    title: str
    status: str
    occurred_at: datetime
    business_date: date
    route: str
    link_id: uuid.UUID
    category: str
    customer_id: uuid.UUID | None
    todo: bool
    done: bool
    due_date: date | None
    due_at: datetime | None


class BusinessPage(BaseModel):
    data: list[BusinessEntry]
    count: int
    available_domains: dict[str, str]


class SummaryView(BaseModel):
    todo: int
    done: int
    overdue: int
    unread: int
    recent: list[BusinessEntry]


class NoticePage(BaseModel):
    data: list[NoticeView]
    count: int
    unread_count: int


def notice_query(session: SessionDep, user: CurrentUser) -> Any:
    employee = employee_for(session, user)
    return (
        select(InboxNotice, SalesOrder)
        .outerjoin(SalesOrder, col(SalesOrder.id) == col(InboxNotice.order_id))
        .where(
            col(InboxNotice.recipient_id) == (employee.id if employee else None),
            or_(
                and_(
                    col(InboxNotice.source_type).in_(["shipment", "dispatch_deadline"]),
                    visible_orders(session, user),
                ),
                notice_filter(session, user),
            ),
        )
    )


def entries(
    session: SessionDep,
    user: CurrentUser,
    employee_id: uuid.UUID | None = None,
    item_id: uuid.UUID | None = None,
) -> tuple[Any, dict[str, str]]:
    choices = sources(session, user, employee_id, item_id)
    if not choices:
        # Keep the exact SQL shape while returning no rows to unconfigured accounts.
        from app.modules.customers.models import Customer
        from app.modules.workbench.queries import local_date, project

        fallback = project(
            "customers",
            Customer,
            Customer.code,
            Customer.name,
            literal("inactive"),
            Customer.created_at,
            local_date(Customer.created_at),
            "/customers",
            false(),
        )[0]
        return fallback.subquery(), {}
    return union_all(*choices.values()).subquery(), {k: LABELS[k] for k in choices}


def late(view: Any) -> Any:
    today = get_datetime_utc().astimezone(ZoneInfo("Asia/Shanghai")).date()
    return and_(
        view.c.todo, or_(view.c.due_date < today, view.c.due_at <= get_datetime_utc())
    )


@router.get("/business", response_model=BusinessPage)
def business(
    session: SessionDep,
    user: CurrentUser,
    domain: Domain | None = None,
    search: str = Query("", max_length=100),
    status: str = Query("", max_length=40),
    category: str = Query("", max_length=100),
    customer_id: uuid.UUID | None = None,
    employee_id: uuid.UUID | None = None,
    item_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    tab: Literal["all", "todo", "done", "overdue", "recent"] = "all",
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> BusinessPage:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "开始日期不能晚于结束日期")
    with read_context(session):
        view, available = entries(session, user, employee_id, item_id)
        clauses = []
        if domain:
            clauses.append(view.c.domain == domain)
        if search:
            term = "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            clauses.append(or_(view.c.code.ilike(term), view.c.title.ilike(term)))
        if status:
            clauses.append(view.c.status == status)
        if category:
            clauses.append(view.c.category == category)
        if customer_id:
            clauses.append(view.c.customer_id == customer_id)
        if date_from:
            clauses.append(view.c.business_date >= date_from)
        if date_to:
            clauses.append(view.c.business_date <= date_to)
        if tab == "todo":
            clauses.append(view.c.todo)
        elif tab == "done":
            clauses.append(view.c.done)
        elif tab == "overdue":
            clauses.append(late(view))
        count = session.execute(
            select(func.count()).select_from(view).where(*clauses)
        ).scalar_one()
        rows = (
            session.execute(
                select(view)
                .where(*clauses)
                .order_by(view.c.occurred_at.desc(), view.c.domain, view.c.id)
                .offset(offset)
                .limit(limit)
            )
            .mappings()
            .all()
        )
        return BusinessPage(
            data=[BusinessEntry.model_validate(r) for r in rows],
            count=count,
            available_domains=available,
        )


@router.get("/summary", response_model=SummaryView)
def summary(session: SessionDep, user: CurrentUser) -> SummaryView:
    with read_context(session):
        view, _ = entries(session, user)
        todo, done, overdue = session.execute(
            select(
                func.count().filter(view.c.todo),
                func.count().filter(view.c.done),
                func.count().filter(late(view)),
            ).select_from(view)
        ).one()
        notices = notice_query(session, user).subquery()
        unread = session.execute(
            select(func.count())
            .select_from(notices)
            .where(notices.c.is_read.is_(False))
        ).scalar_one()
        recent = (
            session.execute(
                select(view)
                .order_by(view.c.occurred_at.desc(), view.c.domain, view.c.id)
                .limit(5)
            )
            .mappings()
            .all()
        )
        return SummaryView(
            todo=todo,
            done=done,
            overdue=overdue,
            unread=unread,
            recent=[BusinessEntry.model_validate(r) for r in recent],
        )


def source_codes(
    session: SessionDep, notices: list[InboxNotice]
) -> dict[tuple[str, uuid.UUID], str]:
    from app.modules.feedback.models import BusinessFeedback
    from app.modules.laboratory.models import LabReport, LabRequest
    from app.modules.matters.models import DepartmentMatter
    from app.modules.service_records.models import ServiceRecord

    result = {}
    models: list[tuple[str, Any]] = [
        ("service_record", ServiceRecord),
        ("feedback", BusinessFeedback),
        ("lab_request", LabRequest),
        ("lab_report", LabReport),
        ("matter", DepartmentMatter),
    ]
    for kind, model in models:
        ids = [n.source_id for n in notices if n.source_type == kind]
        if ids:
            for id, code in session.execute(
                select(model.id, model.code).where(model.id.in_(ids))
            ).all():
                result[(kind, id)] = code
    return result


@router.get("/notices", response_model=NoticePage)
def notifications(
    session: SessionDep,
    user: CurrentUser,
    unread: bool | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> NoticePage:
    with read_context(session):
        query = notice_query(session, user)
        unread_count = session.execute(
            select(func.count()).select_from(
                query.where(col(InboxNotice.is_read).is_(False)).subquery()
            )
        ).scalar_one()
        if unread is not None:
            query = query.where(col(InboxNotice.is_read).is_(not unread))
        count = session.execute(
            select(func.count()).select_from(query.subquery())
        ).scalar_one()
        rows = session.execute(
            query.order_by(col(InboxNotice.created_at).desc(), InboxNotice.id)
            .offset(offset)
            .limit(limit)
        ).all()
        codes = source_codes(session, [r[0] for r in rows])
        return NoticePage(
            data=[
                NoticeView(
                    **notice.model_dump(exclude={"dedupe_key", "recipient_id"}),
                    order_code=order.code if order else "",
                    source_code=codes.get((notice.source_type, notice.source_id), ""),
                )
                for notice, order in rows
            ],
            count=count,
            unread_count=unread_count,
        )


class EntityChoice(BaseModel):
    id: uuid.UUID
    code: str
    name: str


class QueryOptions(BaseModel):
    customers: list[EntityChoice]
    products: list[EntityChoice]
    people: list[EntityChoice]


@router.get("/options", response_model=QueryOptions)
def options(session: SessionDep, user: CurrentUser) -> QueryOptions:
    from sqlalchemy import String, cast, exists, true
    from sqlalchemy.dialects.postgresql import JSONB

    from app.modules.catalog.models import CatalogItem
    from app.modules.customers.models import Customer
    from app.modules.feedback.models import BusinessFeedback
    from app.modules.feedback.policy import feedback_filter
    from app.modules.laboratory.models import LabRequest
    from app.modules.laboratory.policy import lab_filter
    from app.modules.organization.models import Employee
    from app.modules.organization.personnel import person_scope
    from app.modules.organization.policy import roles_for
    from app.modules.production.models import WorkOrder
    from app.modules.production.policy import work_filter
    from app.modules.sales.models import SalesOrderLine
    from app.modules.sales.policy import order_filter
    from app.modules.service_records.models import ServiceProduct, ServiceRecord
    from app.modules.service_records.policy import service_filter

    with read_context(session):
        view, _ = entries(session, user)
        customers = session.execute(
            select(col(Customer.id), col(Customer.code), col(Customer.name))
            .where(
                col(Customer.id).in_(
                    select(view.c.customer_id).where(view.c.customer_id.is_not(None))
                )
            )
            .order_by(col(Customer.code))
            .limit(100)
        ).all()
        permissions = {p for r in roles_for(session, user) for p in r.permissions}
        allowed = (
            true()
            if user.is_superuser or "catalog.read" in permissions
            else or_(
                col(CatalogItem.id).in_(
                    select(col(WorkOrder.item_id)).where(work_filter(session, user))
                ),
                col(CatalogItem.id).in_(
                    select(col(SalesOrderLine.item_id))
                    .join(
                        SalesOrder, col(SalesOrder.id) == col(SalesOrderLine.order_id)
                    )
                    .where(order_filter(session, user))
                ),
                col(CatalogItem.id).in_(
                    select(col(ServiceProduct.item_id))
                    .join(
                        ServiceRecord,
                        col(ServiceRecord.id) == col(ServiceProduct.service_id),
                    )
                    .where(service_filter(session, user))
                ),
                exists(
                    select(col(LabRequest.id)).where(
                        lab_filter(session, user),
                        cast(col(LabRequest.products), JSONB).contains(
                            func.jsonb_build_array(
                                func.jsonb_build_object(
                                    "id", cast(col(CatalogItem.id), String)
                                )
                            )
                        ),
                    )
                ),
                exists(
                    select(col(BusinessFeedback.id)).where(
                        feedback_filter(session, user),
                        cast(col(BusinessFeedback.products), JSONB).contains(
                            func.jsonb_build_array(
                                func.jsonb_build_object(
                                    "id", cast(col(CatalogItem.id), String)
                                )
                            )
                        ),
                    )
                ),
            )
        )
        products = session.execute(
            select(col(CatalogItem.id), col(CatalogItem.code), col(CatalogItem.name))
            .where(allowed)
            .order_by(col(CatalogItem.code))
            .limit(100)
        ).all()
        actor = employee_for(session, user)
        people_scope = (
            true()
            if user.is_superuser or "customers.read" in permissions
            else person_scope(session, user, "people.read")
            if "people.read" in permissions
            else or_(
                col(Employee.id) == (actor.id if actor else None),
                col(Employee.department_id) == actor.department_id
                if actor
                and permissions
                & {"matters.receive", "matters.assign", "lab.assign", "feedback.assign"}
                else false(),
            )
        )
        people = session.execute(
            select(col(Employee.id), col(Employee.name))
            .where(people_scope)
            .order_by(col(Employee.name))
            .limit(100)
        ).all()
        return QueryOptions(
            customers=[EntityChoice(id=i, code=c, name=n) for i, c, n in customers],
            products=[EntityChoice(id=i, code=c, name=n) for i, c, n in products],
            people=[EntityChoice(id=i, code="", name=n) for i, n in people],
        )
