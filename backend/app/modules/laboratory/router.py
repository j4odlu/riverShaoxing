import uuid
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.catalog.models import CatalogItem
from app.modules.customers.models import Customer
from app.modules.feedback.models import BusinessFeedback, ServiceRouting
from app.modules.feedback.policy import feedback_filter
from app.modules.feedback.router import PersonOption, person_name
from app.modules.files.models import BusinessAttachment
from app.modules.laboratory import reports, service
from app.modules.laboratory.models import (
    ExecutionInput,
    LabAction,
    LabCreate,
    LabExecution,
    LabHistory,
    LabReport,
    LabRequest,
    LabUpdate,
    ReportAction,
    ReportCreate,
    ReportUpdate,
)
from app.modules.laboratory.policy import (
    internal_filter,
    lab_access,
    lab_filter,
    report_access,
    report_filter,
)
from app.modules.organization.models import Department, Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.organization.read_context import read_context
from app.modules.sales.models import FulfillmentTask
from app.modules.service_records.models import ServiceRecord
from app.modules.service_records.policy import customer_scope, service_filter
from app.modules.service_records.router import CustomerOption, OrderOption

router = APIRouter(prefix="/laboratory", tags=["laboratory"])


class ExecutionView(BaseModel):
    id: uuid.UUID
    lab_id: uuid.UUID
    executor_id: uuid.UUID
    executor_name: str
    execution_date: date
    content: str
    method: str
    process: str
    data_text: str
    result: str
    conclusion: str
    outcome: str
    remarks: str
    created_at: datetime


class ReportView(BaseModel):
    id: uuid.UUID
    lab_id: uuid.UUID
    code: str
    name: str
    version: int
    revision: int
    report_date: date
    summary: str
    compiler_id: uuid.UUID
    compiler_name: str
    previous_report_id: uuid.UUID | None
    correction_reason: str
    status: str
    confirmed_at: datetime | None
    confirmed_name: str
    published_at: datetime | None
    published_name: str
    created_at: datetime
    file_count: int


class ReportPage(BaseModel):
    data: list[ReportView]
    count: int


class LabHistoryView(LabHistory):
    actor_name: str
    assignee_name: str


class LabView(BaseModel):
    id: uuid.UUID
    code: str
    customer_id: uuid.UUID
    customer_code: str
    customer_name: str
    applicant_id: uuid.UUID
    applicant_name: str
    sales_employee_id: uuid.UUID
    sales_name: str
    technical_employee_id: uuid.UUID
    technical_name: str
    current_sales_name: str
    current_technical_name: str
    name: str
    purpose: str
    requirements: str
    sample_description: str
    desired_date: date
    products: list[dict[str, Any]]
    service_id: uuid.UUID | None
    feedback_id: uuid.UUID | None
    lab_department_id: uuid.UUID | None
    department_name: str
    assignee_id: uuid.UUID | None
    assignee_name: str
    planned_date: date | None
    status: str
    version: int
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    execution_completed_at: datetime | None
    internal_access: bool
    task_id: uuid.UUID | None
    task_status: str
    history: list[LabHistoryView]
    executions: list[ExecutionView]
    reports: list[ReportView]


class LabPage(BaseModel):
    data: list[LabView]
    count: int


class LabOptions(BaseModel):
    customers: list[CustomerOption]
    products: list[CustomerOption]
    services: list[OrderOption]
    feedback: list[OrderOption]
    people: list[PersonOption]


def execution_view(session: SessionDep, obj: LabExecution) -> ExecutionView:
    return ExecutionView(
        **obj.model_dump(exclude={"request_id", "request_hash", "created_by"}),
        executor_name=person_name(session, obj.executor_id),
    )


def report_views(session: SessionDep, rows: Sequence[LabReport]) -> list[ReportView]:
    if not rows:
        return []
    employees = session.exec(
        select(Employee).where(
            or_(
                col(Employee.id).in_({r.compiler_id for r in rows}),
                col(Employee.user_id).in_(
                    {i for r in rows for i in (r.confirmed_by, r.published_by) if i}
                ),
            )
        )
    ).all()
    names = {e.id: e.name for e in employees}
    accounts = {e.user_id: e.name for e in employees}
    counts = dict(
        session.exec(
            select(BusinessAttachment.object_id, func.count())
            .where(
                col(BusinessAttachment.object_type) == "lab_report",
                col(BusinessAttachment.object_id).in_([r.id for r in rows]),
            )
            .group_by(col(BusinessAttachment.object_id))
        ).all()
    )
    return [
        ReportView(
            **r.model_dump(
                exclude={
                    "request_id",
                    "request_hash",
                    "created_by",
                    "confirmed_by",
                    "published_by",
                }
            ),
            compiler_name=names.get(r.compiler_id, "历史员工"),
            confirmed_name=accounts.get(r.confirmed_by, "历史账号")
            if r.confirmed_by
            else "",
            published_name=accounts.get(r.published_by, "历史账号")
            if r.published_by
            else "",
            file_count=counts.get(r.id, 0),
        )
        for r in rows
    ]


def report_view(session: SessionDep, obj: LabReport) -> ReportView:
    return report_views(session, [obj])[0]


def views(
    session: SessionDep, user: CurrentUser, rows: Sequence[LabRequest]
) -> list[LabView]:
    if not rows:
        return []
    ids = [r.id for r in rows]
    with read_context(session):
        internal_ids = set(
            session.exec(
                select(col(LabRequest.id)).where(
                    col(LabRequest.id).in_(ids), internal_filter(session, user)
                )
            ).all()
        )
        report_rows = session.exec(
            select(LabReport)
            .where(col(LabReport.lab_id).in_(ids), report_filter(session, user))
            .order_by(col(LabReport.version).desc())
        ).all()
    customers = {
        c.id: c
        for c in session.exec(
            select(Customer).where(col(Customer.id).in_({r.customer_id for r in rows}))
        ).all()
    }
    tasks = {
        t.source_id: t
        for t in session.exec(
            select(FulfillmentTask).where(
                col(FulfillmentTask.kind) == "laboratory",
                col(FulfillmentTask.source_id).in_(ids),
            )
        ).all()
    }
    history = session.exec(
        select(LabHistory)
        .where(col(LabHistory.lab_id).in_(ids))
        .order_by(col(LabHistory.sequence))
    ).all()
    executions = (
        session.exec(
            select(LabExecution)
            .where(col(LabExecution.lab_id).in_(internal_ids))
            .order_by(col(LabExecution.created_at))
        ).all()
        if internal_ids
        else []
    )
    employee_ids = {
        i
        for r in rows
        for i in (
            r.applicant_id,
            r.sales_employee_id,
            r.technical_employee_id,
            r.assignee_id,
        )
        if i
    }
    employee_ids.update(
        i
        for c in customers.values()
        for i in (c.sales_employee_id, c.technical_employee_id)
    )
    employee_ids.update(i for h in history for i in (h.actor_id, h.assignee_id) if i)
    employee_ids.update(e.executor_id for e in executions)
    names = {
        e.id: e.name
        for e in session.exec(
            select(Employee).where(col(Employee.id).in_(employee_ids))
        ).all()
    }
    departments = {
        d.id: d.name
        for d in session.exec(
            select(Department).where(
                col(Department.id).in_(
                    {r.lab_department_id for r in rows if r.lab_department_id}
                )
            )
        ).all()
    }
    histories: dict[uuid.UUID, list[LabHistoryView]] = {i: [] for i in ids}
    execution_map: dict[uuid.UUID, list[ExecutionView]] = {i: [] for i in ids}
    reports_map: dict[uuid.UUID, list[ReportView]] = {i: [] for i in ids}

    def person(eid: uuid.UUID | None) -> str:
        return names.get(eid, "历史员工") if eid else ""

    for h in history:
        histories[h.lab_id].append(
            LabHistoryView(
                **h.model_dump(),
                actor_name=person(h.actor_id),
                assignee_name=person(h.assignee_id),
            )
        )
    for e in executions:
        execution_map[e.lab_id].append(
            ExecutionView(
                **e.model_dump(exclude={"request_id", "request_hash", "created_by"}),
                executor_name=person(e.executor_id),
            )
        )
    for r in report_views(session, report_rows):
        reports_map[r.lab_id].append(r)
    result = []
    for obj in rows:
        customer, task = customers[obj.customer_id], tasks.get(obj.id)
        result.append(
            LabView(
                **obj.model_dump(exclude={"request_id", "request_hash", "created_by"}),
                applicant_name=person(obj.applicant_id),
                sales_name=person(obj.sales_employee_id),
                technical_name=person(obj.technical_employee_id),
                current_sales_name=person(customer.sales_employee_id),
                current_technical_name=person(customer.technical_employee_id),
                department_name=departments.get(obj.lab_department_id, "")
                if obj.lab_department_id
                else "",
                assignee_name=person(obj.assignee_id),
                internal_access=obj.id in internal_ids,
                task_id=task.id if task else None,
                task_status=task.status if task else "",
                history=histories[obj.id],
                executions=execution_map[obj.id],
                reports=reports_map[obj.id],
            )
        )
    return result


def view(session: SessionDep, user: CurrentUser, obj: LabRequest) -> LabView:
    return views(session, user, [obj])[0]


@router.get("/options", response_model=LabOptions)
def options(
    session: SessionDep,
    user: CurrentUser,
    customer_id: uuid.UUID | None = None,
    lab_id: uuid.UUID | None = None,
    for_create: bool = False,
) -> LabOptions:
    require(session, user, "lab.read")
    if for_create:
        require(session, user, "lab.create")
    related = select(col(LabRequest.customer_id)).where(lab_filter(session, user))
    clauses = [
        customer_scope(session, user, "lab.read")
        if for_create
        else or_(
            customer_scope(session, user, "lab.read"), col(Customer.id).in_(related)
        )
    ]
    if for_create:
        clauses.extend(
            [
                customer_scope(session, user, "lab.create"),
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
    feedback = (
        session.exec(
            select(BusinessFeedback)
            .where(
                col(BusinessFeedback.customer_id) == customer_id,
                col(BusinessFeedback.customer_id).in_(allowed),
                col(BusinessFeedback.status).notin_(["draft", "cancelled"]),
                feedback_filter(session, user),
            )
            .limit(100)
        ).all()
        if customer_id
        else []
    )
    catalog_allowed = user.is_superuser or any(
        "catalog.read" in r.permissions for r in roles_for(session, user)
    )
    ids = (
        {
            uuid.UUID(p["id"])
            for row in session.exec(
                select(LabRequest).where(lab_filter(session, user))
            ).all()
            for p in row.products
        }
        if not catalog_allowed
        else set()
    )
    products = session.exec(
        select(CatalogItem)
        .where(
            col(CatalogItem.is_active).is_(True),
            true() if catalog_allowed else col(CatalogItem.id).in_(ids),
        )
        .limit(100)
    ).all()
    can_assign = user.is_superuser or any(
        "lab.assign" in r.permissions for r in roles_for(session, user)
    )
    routing = session.get(ServiceRouting, 1)
    department = routing.lab_department_id if routing else None
    if lab_id:
        request = lab_access(session, user, lab_id)
        department = request.lab_department_id
    employees = (
        session.exec(
            select(Employee).where(
                col(Employee.department_id) == department,
                col(Employee.is_active).is_(True),
            )
        ).all()
        if can_assign and department
        else []
    )
    return LabOptions(
        customers=[
            CustomerOption(id=c.id, code=c.code, name=c.name) for c in customers
        ],
        products=[CustomerOption(id=p.id, code=p.code, name=p.name) for p in products],
        services=[OrderOption(id=s.id, code=s.code) for s in services],
        feedback=[OrderOption(id=f.id, code=f.code) for f in feedback],
        people=[
            PersonOption(id=e.id, name=e.name, department_id=e.department_id)
            for e in employees
        ],
    )


@router.get("/reports", response_model=ReportPage)
def report_records(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    lab_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> ReportPage:
    with read_context(session):
        require(session, user, "lab.read")
        clauses = [report_filter(session, user)]
        if lab_id:
            clauses.append(col(LabReport.lab_id) == lab_id)
        if customer_id:
            clauses.append(
                col(LabReport.lab_id).in_(
                    select(col(LabRequest.id)).where(
                        col(LabRequest.customer_id) == customer_id
                    )
                )
            )
        if search:
            term = "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            clauses.append(
                or_(col(LabReport.code).ilike(term), col(LabReport.name).ilike(term))
            )
        count = session.exec(
            select(func.count()).select_from(LabReport).where(*clauses)
        ).one()
        rows = session.exec(
            select(LabReport)
            .where(*clauses)
            .order_by(col(LabReport.created_at).desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return ReportPage(data=report_views(session, rows), count=count)


@router.get("/reports/{report_id}", response_model=ReportView)
def report_detail(
    report_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> ReportView:
    return report_view(session, report_access(session, user, report_id))


@router.put("/reports/{report_id}", response_model=ReportView)
def update_report(
    report_id: uuid.UUID, data: ReportUpdate, session: SessionDep, user: CurrentUser
) -> ReportView:
    report = report_access(session, user, report_id, "lab.report")
    return report_view(
        session, reports.save_report(session, user, report.lab_id, data, report_id)
    )


@router.post("/reports/{report_id}/{action}", response_model=ReportView)
def report_action(
    report_id: uuid.UUID,
    action: Literal["confirm", "publish"],
    data: ReportAction,
    session: SessionDep,
    user: CurrentUser,
) -> ReportView:
    return report_view(
        session, reports.change_report(session, user, report_id, action, data)
    )


@router.get("/", response_model=LabPage)
def records(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    status: str | None = None,
    customer_id: uuid.UUID | None = None,
    service_id: uuid.UUID | None = None,
    feedback_id: uuid.UUID | None = None,
    mine: bool = False,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> LabPage:
    with read_context(session):
        require(session, user, "lab.read")
        clauses = [lab_filter(session, user)]
        if search:
            term = "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            clauses.append(
                or_(
                    col(LabRequest.code).ilike(term),
                    col(LabRequest.name).ilike(term),
                    col(LabRequest.customer_name).ilike(term),
                )
            )
        for key, value in (
            ("status", status),
            ("customer_id", customer_id),
            ("service_id", service_id),
            ("feedback_id", feedback_id),
        ):
            if value:
                clauses.append(getattr(LabRequest, key) == value)
        if mine:
            employee = employee_for(session, user)
            if not employee:
                raise HTTPException(403, "请关联员工")
            clauses.append(
                or_(
                    col(LabRequest.applicant_id) == employee.id,
                    col(LabRequest.assignee_id) == employee.id,
                    col(LabRequest.lab_department_id) == employee.department_id,
                )
            )
        count = session.exec(
            select(func.count()).select_from(LabRequest).where(*clauses)
        ).one()
        rows = session.exec(
            select(LabRequest)
            .where(*clauses)
            .order_by(col(LabRequest.created_at).desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return LabPage(data=views(session, user, rows), count=count)


@router.post("/", response_model=LabView)
def create_request(data: LabCreate, session: SessionDep, user: CurrentUser) -> LabView:
    return view(session, user, service.save_request(session, user, data))


@router.get("/{object_id}", response_model=LabView)
def detail(object_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> LabView:
    return view(session, user, lab_access(session, user, object_id))


@router.put("/{object_id}", response_model=LabView)
def update_request(
    object_id: uuid.UUID, data: LabUpdate, session: SessionDep, user: CurrentUser
) -> LabView:
    return view(session, user, service.save_request(session, user, data, object_id))


@router.post("/{object_id}/{action}", response_model=LabView)
def action(
    object_id: uuid.UUID,
    action: Literal[
        "submit", "receive", "assign", "return", "cancel", "start", "complete"
    ],
    data: LabAction,
    session: SessionDep,
    user: CurrentUser,
) -> LabView:
    return view(
        session, user, service.change_request(session, user, object_id, action, data)
    )


@router.post("/{object_id}/executions/add", response_model=ExecutionView)
def add_execution(
    object_id: uuid.UUID, data: ExecutionInput, session: SessionDep, user: CurrentUser
) -> ExecutionView:
    return execution_view(
        session, service.add_execution(session, user, object_id, data)
    )


@router.post("/{object_id}/reports/add", response_model=ReportView)
def create_report(
    object_id: uuid.UUID, data: ReportCreate, session: SessionDep, user: CurrentUser
) -> ReportView:
    return report_view(session, reports.save_report(session, user, object_id, data))


@router.get("/{object_id}/audit", response_model=list[AuditLog])
def audit(
    object_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    lab_access(session, user, object_id)
    return list(
        session.exec(
            select(AuditLog)
            .where(
                audit_filter(session, user),
                or_(
                    col(AuditLog.object_id) == object_id,
                    col(AuditLog.object_id).in_(
                        select(col(LabExecution.id)).where(
                            col(LabExecution.lab_id) == object_id
                        )
                    ),
                    col(AuditLog.object_id).in_(
                        select(col(LabReport.id)).where(
                            col(LabReport.lab_id) == object_id
                        )
                    ),
                ),
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )


def audit_filter(session: SessionDep, user: CurrentUser) -> Any:
    from sqlalchemy import and_

    readable = select(col(LabRequest.id)).where(lab_filter(session, user))
    editable = select(col(LabRequest.id)).where(lab_filter(session, user, "lab.update"))
    internal = select(col(LabRequest.id)).where(
        lab_filter(session, user), internal_filter(session, user)
    )
    public_reports = select(col(LabReport.id)).where(
        report_filter(session, user), col(LabReport.status) == "published"
    )
    internal_reports = select(col(LabReport.id)).where(
        col(LabReport.lab_id).in_(internal)
    )
    executions = select(col(LabExecution.id)).where(
        col(LabExecution.lab_id).in_(internal)
    )
    return or_(
        col(AuditLog.object_type).notin_(
            ["lab_request", "lab_execution", "lab_report"]
        ),
        and_(
            col(AuditLog.object_type) == "lab_request",
            col(AuditLog.object_id).in_(readable),
            or_(
                col(AuditLog.action) != "lab.save",
                col(AuditLog.object_id).in_(editable),
            ),
        ),
        and_(
            col(AuditLog.object_type) == "lab_execution",
            col(AuditLog.object_id).in_(executions),
        ),
        and_(
            col(AuditLog.object_type) == "lab_report",
            or_(
                col(AuditLog.object_id).in_(internal_reports),
                and_(
                    col(AuditLog.object_id).in_(public_reports),
                    col(AuditLog.action) == "lab.report.publish",
                ),
            ),
        ),
    )
