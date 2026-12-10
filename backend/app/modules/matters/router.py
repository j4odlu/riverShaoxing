import uuid
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.models import get_datetime_utc
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record
from app.modules.matters import service
from app.modules.matters.models import (
    DepartmentMatter,
    MatterAction,
    MatterCreate,
    MatterHistory,
    MatterKind,
    MatterRouting,
    MatterRoutingInput,
    MatterUpdate,
)
from app.modules.matters.policy import matter_access, matter_filter
from app.modules.organization.models import Department, Employee
from app.modules.organization.policy import employee_for, require
from app.modules.organization.service import commit
from app.modules.sales.models import FulfillmentTask

router = APIRouter(prefix="/matters", tags=["matters"])


class Choice(BaseModel):
    id: uuid.UUID
    name: str


class PersonChoice(Choice):
    department_id: uuid.UUID


class RoutingView(BaseModel):
    kind: str
    department_id: uuid.UUID
    department_name: str


class MatterOptions(BaseModel):
    routes: list[RoutingView]
    people: list[PersonChoice]


class HistoryView(MatterHistory):
    actor_name: str
    assignee_name: str


class MatterView(BaseModel):
    id: uuid.UUID
    code: str
    kind: str
    title: str
    description: str
    requested_date: date | None
    creator_id: uuid.UUID
    creator_name: str
    creator_department_id: uuid.UUID
    department_id: uuid.UUID | None
    department_name: str
    assignee_id: uuid.UUID | None
    assignee_name: str
    status: str
    result: str
    version: int
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    completed_at: datetime | None
    overdue: bool
    task_id: uuid.UUID | None
    task_status: str
    history: list[HistoryView]


class MatterPage(BaseModel):
    data: list[MatterView]
    count: int


def employee_name(session: SessionDep, object_id: uuid.UUID | None) -> str:
    person = session.get(Employee, object_id) if object_id else None
    return person.name if person else ""


def view(session: SessionDep, obj: DepartmentMatter) -> MatterView:
    department = (
        session.get(Department, obj.department_id) if obj.department_id else None
    )
    task = session.exec(
        select(FulfillmentTask).where(
            col(FulfillmentTask.kind) == "matter",
            col(FulfillmentTask.source_id) == obj.id,
        )
    ).first()
    history = session.exec(
        select(MatterHistory)
        .where(col(MatterHistory.matter_id) == obj.id)
        .order_by(col(MatterHistory.sequence))
    ).all()
    return MatterView(
        **obj.model_dump(exclude={"request_id", "request_hash", "created_by"}),
        creator_name=employee_name(session, obj.creator_id),
        department_name=department.name if department else "",
        assignee_name=employee_name(session, obj.assignee_id),
        task_id=task.id if task else None,
        task_status=task.status if task else "",
        overdue=bool(
            obj.requested_date
            and obj.requested_date
            < get_datetime_utc().astimezone(ZoneInfo("Asia/Shanghai")).date()
            and obj.status not in ("draft", "completed", "cancelled")
        ),
        history=[
            HistoryView(
                **h.model_dump(),
                actor_name=employee_name(session, h.actor_id),
                assignee_name=employee_name(session, h.assignee_id),
            )
            for h in history
        ],
    )


@router.get("/routing", response_model=list[RoutingView])
def routing(session: SessionDep, user: CurrentUser) -> list[RoutingView]:
    require(session, user, "organization.manage")
    return [
        RoutingView(kind=r.kind, department_id=r.department_id, department_name=d.name)
        for r, d in session.exec(
            select(MatterRouting, Department).join(
                Department, col(Department.id) == col(MatterRouting.department_id)
            )
        ).all()
    ]


@router.put("/routing", response_model=RoutingView)
def save_routing(
    data: MatterRoutingInput, session: SessionDep, user: CurrentUser
) -> RoutingView:
    require(session, user, "organization.manage")
    department = session.get(Department, data.department_id)
    if not department:
        raise HTTPException(422, "接收部门不存在")
    obj = session.get(MatterRouting, data.kind)
    before = obj.model_dump(mode="json") if obj else {}
    if obj:
        obj.department_id = data.department_id
    else:
        obj = MatterRouting(**data.model_dump())
    session.add(obj)
    record(
        session,
        user,
        "matter.routing",
        "matter_routing",
        department.id,
        data.kind,
        before,
        obj.model_dump(mode="json"),
    )
    commit(session)
    session.refresh(obj)
    return RoutingView(
        kind=obj.kind, department_id=obj.department_id, department_name=department.name
    )


@router.get("/options", response_model=MatterOptions)
def options(
    session: SessionDep, user: CurrentUser, object_id: uuid.UUID | None = None
) -> MatterOptions:
    require(session, user, "matters.read")
    people: list[Employee] = []
    if object_id:
        obj = matter_access(session, user, object_id, "matters.assign")
        people = list(
            session.exec(
                select(Employee).where(
                    col(Employee.department_id) == obj.department_id,
                    col(Employee.is_active).is_(True),
                )
            ).all()
        )
    return MatterOptions(
        routes=[
            RoutingView(
                kind=r.kind, department_id=r.department_id, department_name=d.name
            )
            for r, d in session.exec(
                select(MatterRouting, Department).join(
                    Department, col(Department.id) == col(MatterRouting.department_id)
                )
            ).all()
        ],
        people=[
            PersonChoice(id=p.id, name=p.name, department_id=p.department_id)
            for p in people
        ],
    )


@router.get("/", response_model=MatterPage)
def records(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    kind: MatterKind | None = None,
    status: str | None = None,
    creator_id: uuid.UUID | None = None,
    assignee_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    mine: bool = False,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> MatterPage:
    require(session, user, "matters.read")
    clauses = [matter_filter(session, user)]
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "开始日期不能晚于结束日期")
    if search:
        term = "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
        clauses.append(
            or_(
                col(DepartmentMatter.code).ilike(term),
                col(DepartmentMatter.title).ilike(term),
            )
        )
    for key, value in (
        ("kind", kind),
        ("status", status),
        ("creator_id", creator_id),
        ("assignee_id", assignee_id),
    ):
        if value:
            clauses.append(getattr(DepartmentMatter, key) == value)
    if date_from:
        clauses.append(
            col(DepartmentMatter.created_at)
            >= datetime.combine(
                date_from, datetime.min.time(), ZoneInfo("Asia/Shanghai")
            )
        )
    if date_to and date_to < date.max:
        from datetime import timedelta

        clauses.append(
            col(DepartmentMatter.created_at)
            < datetime.combine(
                date_to + timedelta(days=1),
                datetime.min.time(),
                ZoneInfo("Asia/Shanghai"),
            )
        )
    if mine:
        employee = employee_for(session, user)
        if not employee:
            raise HTTPException(403, "未关联员工")
        clauses.append(
            or_(
                col(DepartmentMatter.creator_id) == employee.id,
                col(DepartmentMatter.assignee_id) == employee.id,
                col(DepartmentMatter.department_id) == employee.department_id,
            )
        )
    count = session.exec(
        select(func.count()).select_from(DepartmentMatter).where(*clauses)
    ).one()
    rows = session.exec(
        select(DepartmentMatter)
        .where(*clauses)
        .order_by(col(DepartmentMatter.created_at).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return MatterPage(data=[view(session, o) for o in rows], count=count)


@router.post("/", response_model=MatterView)
def create_matter(
    data: MatterCreate, session: SessionDep, user: CurrentUser
) -> MatterView:
    return view(session, service.save_matter(session, user, data))


@router.get("/{object_id}", response_model=MatterView)
def detail(object_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> MatterView:
    return view(session, matter_access(session, user, object_id))


@router.put("/{object_id}", response_model=MatterView)
def update_matter(
    object_id: uuid.UUID, data: MatterUpdate, session: SessionDep, user: CurrentUser
) -> MatterView:
    return view(session, service.save_matter(session, user, data, object_id))


@router.post("/{object_id}/{action}", response_model=MatterView)
def action(
    object_id: uuid.UUID,
    action: Literal[
        "submit", "cancel", "receive", "assign", "start", "progress", "complete"
    ],
    data: MatterAction,
    session: SessionDep,
    user: CurrentUser,
) -> MatterView:
    return view(session, service.act(session, user, object_id, action, data))


@router.get("/{object_id}/audit", response_model=list[AuditLog])
def audit(
    object_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    matter_access(session, user, object_id)
    editable = session.exec(
        select(DepartmentMatter).where(
            col(DepartmentMatter.id) == object_id,
            matter_filter(session, user, "matters.update"),
        )
    ).first()
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_type) == "matter",
                col(AuditLog.object_id) == object_id,
                true() if editable else col(AuditLog.action) != "matter.save",
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )
