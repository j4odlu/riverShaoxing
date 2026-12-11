import uuid
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.inventory.models import StockDocument, StockLine, Warehouse
from app.modules.inventory.policy import warehouse_filter
from app.modules.inventory.router import StockView, view_document
from app.modules.organization.models import Department, Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.organization.read_context import read_context
from app.modules.production.models import (
    FinishedReceiptCreate,
    MaterialCreate,
    ProductionRecord,
    RecordCreate,
    WorkOrder,
    WorkOrderCreate,
)
from app.modules.production.policy import work_access, work_filter
from app.modules.production.service import (
    change_work_order,
    create_work_order,
    finished_receipt,
    material_document,
    post_material,
    record_production,
)
from app.modules.sales.models import (
    FulfillmentTask,
    OrderAction,
    SalesOrder,
    SalesOrderLine,
)
from app.modules.shipping.models import Shipment

router = APIRouter(prefix="/production", tags=["production"])


class RecordView(BaseModel):
    id: uuid.UUID
    work_order_id: uuid.UUID
    production_date: date
    executor_id: uuid.UUID
    executor_name: str
    good_quantity: Decimal
    rejected_quantity: Decimal
    cumulative_good: Decimal
    notes: str
    created_at: datetime


class WorkView(BaseModel):
    id: uuid.UUID
    code: str
    order_line_id: uuid.UUID
    order_id: uuid.UUID
    order_code: str
    task_id: uuid.UUID
    item_id: uuid.UUID
    item_code: str
    item_name: str
    specification: str
    unit_name: str
    planned_quantity: Decimal
    completed_quantity: Decimal
    received_quantity: Decimal
    rejected_quantity: Decimal
    department_id: uuid.UUID
    department_name: str
    owner_id: uuid.UUID
    owner_name: str
    start_date: date
    due_date: date
    status: str
    notes: str
    version: int
    created_at: datetime
    documents: list[StockView]
    records: list[RecordView]


class WorkPage(BaseModel):
    data: list[WorkView]
    count: int


class ProductionOption(BaseModel):
    order_line_id: uuid.UUID
    order_code: str
    item_name: str
    item_code: str
    unit_name: str
    quantity: Decimal
    remaining: Decimal


class NamedOption(BaseModel):
    id: uuid.UUID
    name: str


class Options(BaseModel):
    lines: list[ProductionOption]
    employees: list[NamedOption]
    warehouses: list[NamedOption]


def record_view(session: SessionDep, obj: ProductionRecord) -> RecordView:
    employee = session.get(Employee, obj.executor_id)
    return RecordView(
        **obj.model_dump(), executor_name=employee.name if employee else "历史员工"
    )


def work_views(
    session: SessionDep, user: CurrentUser, rows: Sequence[WorkOrder]
) -> list[WorkView]:
    if not rows:
        return []
    ids = [r.id for r in rows]
    managed = select(col(WorkOrder.id)).where(
        col(WorkOrder.id).in_(ids), work_filter(session, user, "production.manage")
    )
    warehouse_ids = select(col(Warehouse.id)).where(warehouse_filter(session, user))
    docs = session.exec(
        select(StockDocument)
        .where(
            col(StockDocument.work_order_id).in_(ids),
            or_(
                col(StockDocument.work_order_id).in_(managed),
                col(StockDocument.warehouse_id).in_(warehouse_ids),
            ),
        )
        .order_by(col(StockDocument.created_at))
    ).all()
    doc_ids = [d.id for d in docs]
    lines = (
        session.exec(
            select(StockLine).where(col(StockLine.document_id).in_(doc_ids))
        ).all()
        if docs
        else []
    )
    shipments = (
        {
            r.stock_document_id: r.id
            for r in session.exec(
                select(Shipment).where(
                    col(Shipment.stock_document_id).in_(
                        [d.id for d in docs if d.kind == "sales_issue"]
                    )
                )
            ).all()
        }
        if any(d.kind == "sales_issue" for d in docs)
        else {}
    )
    records = session.exec(
        select(ProductionRecord)
        .where(col(ProductionRecord.work_order_id).in_(ids))
        .order_by(col(ProductionRecord.created_at))
    ).all()
    people_ids = {r.owner_id for r in rows} | {r.executor_id for r in records}
    people = {
        p.id: p.name
        for p in session.exec(
            select(Employee).where(col(Employee.id).in_(people_ids))
        ).all()
    }
    departments = {
        d.id: d.name
        for d in session.exec(
            select(Department).where(
                col(Department.id).in_({r.department_id for r in rows})
            )
        ).all()
    }
    source_lines = {
        line.id: line
        for line in session.exec(
            select(SalesOrderLine).where(
                col(SalesOrderLine.id).in_({r.order_line_id for r in rows})
            )
        ).all()
    }
    orders = {
        o.id: o
        for o in session.exec(
            select(SalesOrder).where(
                col(SalesOrder.id).in_(
                    {line.order_id for line in source_lines.values()}
                )
            )
        ).all()
    }
    doc_lines: dict[uuid.UUID, list[StockLine]] = {d.id: [] for d in docs}
    work_docs: dict[uuid.UUID, list[StockView]] = {r.id: [] for r in rows}
    work_records: dict[uuid.UUID, list[RecordView]] = {r.id: [] for r in rows}
    for line in lines:
        doc_lines[line.document_id].append(line)
    for d in docs:
        assert d.work_order_id
        work_docs[d.work_order_id].append(
            StockView(
                **d.model_dump(exclude={"request_id", "request_hash"}),
                shipment_id=shipments.get(d.id),
                lines=doc_lines[d.id],
            )
        )
    for r in records:
        work_records[r.work_order_id].append(
            RecordView(
                **r.model_dump(), executor_name=people.get(r.executor_id, "历史员工")
            )
        )
    return [
        WorkView(
            **r.model_dump(),
            owner_name=people.get(r.owner_id, "历史员工"),
            department_name=departments.get(r.department_id, "历史部门"),
            order_id=source_lines[r.order_line_id].order_id,
            order_code=orders[source_lines[r.order_line_id].order_id].code,
            documents=work_docs[r.id],
            records=work_records[r.id],
        )
        for r in rows
    ]


def work_view(session: SessionDep, user: CurrentUser, obj: WorkOrder) -> WorkView:
    return work_views(session, user, [obj])[0]


@router.get("/options", response_model=Options)
def options(
    session: SessionDep, user: CurrentUser, search: str = Query("", max_length=100)
) -> Options:
    with read_context(session):
        require(session, user, "production.manage")
        employee = employee_for(session, user)
        all_scope = user.is_superuser or any(
            "production.manage" in r.permissions and r.customer_scope == "all"
            for r in roles_for(session, user)
        )
        department = (
            true()
            if all_scope
            else col(FulfillmentTask.department_id)
            == (employee.department_id if employee else None)
        )
        rows = session.exec(
            select(SalesOrderLine, SalesOrder)
            .join(SalesOrder, col(SalesOrder.id) == col(SalesOrderLine.order_id))
            .join(FulfillmentTask, col(FulfillmentTask.order_id) == col(SalesOrder.id))
            .where(
                col(FulfillmentTask.kind) == "production",
                col(SalesOrder.status) == "confirmed",
                department,
                col(SalesOrder.code).ilike(
                    "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                ),
            )
            .order_by(col(SalesOrder.created_at).desc())
            .limit(100)
        ).all()
        lines = []
        allocated_by_line = dict(
            session.exec(
                select(
                    col(WorkOrder.order_line_id),
                    func.sum(col(WorkOrder.planned_quantity)),
                )
                .where(
                    col(WorkOrder.order_line_id).in_([line.id for line, _ in rows]),
                    col(WorkOrder.status) != "cancelled",
                )
                .group_by(col(WorkOrder.order_line_id))
            ).all()
        )
        for line, order in rows:
            allocated = allocated_by_line.get(line.id, Decimal("0"))
            lines.append(
                ProductionOption(
                    order_line_id=line.id,
                    order_code=order.code,
                    item_name=line.item_name,
                    item_code=line.item_code,
                    unit_name=line.unit_name,
                    quantity=line.quantity,
                    remaining=line.quantity - allocated,
                )
            )
        employees = session.exec(
            select(Employee).where(
                col(Employee.is_active).is_(True),
                true()
                if all_scope
                else col(Employee.department_id)
                == (employee.department_id if employee else None),
            )
        ).all()
        return Options(
            lines=lines,
            employees=[NamedOption(id=e.id, name=e.name) for e in employees],
            warehouses=[
                NamedOption(id=w.id, name=f"{w.code} · {w.name}")
                for w in session.exec(
                    select(Warehouse).where(col(Warehouse.is_active).is_(True))
                ).all()
            ],
        )


@router.get("/work-orders", response_model=WorkPage)
def works(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> WorkPage:
    with read_context(session):
        require(session, user, "production.read")
        conditions = [work_filter(session, user)]
        if search:
            conditions.append(
                col(WorkOrder.code).ilike(
                    "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                )
            )
        count = session.exec(
            select(func.count()).select_from(WorkOrder).where(*conditions)
        ).one()
        rows = session.exec(
            select(WorkOrder)
            .where(*conditions)
            .order_by(col(WorkOrder.created_at).desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return WorkPage(data=work_views(session, user, rows), count=count)


@router.post("/work-orders", response_model=WorkView)
def create(data: WorkOrderCreate, session: SessionDep, user: CurrentUser) -> WorkView:
    return work_view(session, user, create_work_order(session, user, data))


@router.get("/work-orders/{work_order_id}", response_model=WorkView)
def detail(
    work_order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> WorkView:
    return work_view(session, user, work_access(session, user, work_order_id))


@router.post("/work-orders/{work_order_id}/actions/{action}", response_model=WorkView)
def change(
    work_order_id: uuid.UUID,
    action: Literal["release", "cancel"],
    data: OrderAction,
    session: SessionDep,
    user: CurrentUser,
) -> WorkView:
    return work_view(
        session,
        user,
        change_work_order(
            session, user, work_order_id, action, data.version, data.reason
        ),
    )


@router.post("/work-orders/{work_order_id}/materials", response_model=StockView)
def materials(
    work_order_id: uuid.UUID,
    data: MaterialCreate,
    session: SessionDep,
    user: CurrentUser,
) -> StockView:
    return view_document(session, material_document(session, user, work_order_id, data))


@router.post("/work-orders/{work_order_id}/records", response_model=RecordView)
def add_record(
    work_order_id: uuid.UUID, data: RecordCreate, session: SessionDep, user: CurrentUser
) -> RecordView:
    return record_view(session, record_production(session, user, work_order_id, data))


@router.post("/work-orders/{work_order_id}/finished-receipts", response_model=StockView)
def request_receipt(
    work_order_id: uuid.UUID,
    data: FinishedReceiptCreate,
    session: SessionDep,
    user: CurrentUser,
) -> StockView:
    return view_document(session, finished_receipt(session, user, work_order_id, data))


@router.get("/work-orders/{work_order_id}/audit", response_model=list[AuditLog])
def work_audit(
    work_order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    obj = work_access(session, user, work_order_id)
    view = work_view(session, user, obj)
    ids = [obj.id, *[d.id for d in view.documents], *[r.id for r in view.records]]
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_id).in_(ids),
                col(AuditLog.object_type).in_(
                    ["work_order", "stock_document", "production_record"]
                ),
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )


@router.post("/stock-documents/{document_id}/{action}", response_model=StockView)
def post_stock(
    document_id: uuid.UUID,
    action: Literal["confirm", "reverse"],
    data: OrderAction,
    session: SessionDep,
    user: CurrentUser,
) -> StockView:
    return view_document(
        session,
        post_material(
            session, user, document_id, data.version, action == "reverse", data.reason
        ),
    )
