import asyncio
import logging
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import and_, false, func, or_, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.api.deps import CurrentUser, SessionDep
from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.customers.models import Customer
from app.modules.inventory.models import StockBalance, Warehouse
from app.modules.inventory.policy import warehouse_access, warehouse_filter
from app.modules.organization.models import Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.organization.read_context import read_context
from app.modules.sales.models import FulfillmentTask, SalesOrder
from app.modules.sales.policy import accessible_order, order_filter
from app.modules.shipping.dispatch_models import (
    DispatchDeadline,
    InboxNotice,
    ReadyInput,
)
from app.modules.shipping.models import Shipment, ShippingEvent
from app.modules.shipping.router import (
    FulfillmentLine,
    WarehouseOption,
    fulfillment_for_orders,
    fulfillment_lines,
)
from app.modules.shipping.service import source_access

router = APIRouter(tags=["dispatch"])
logger = logging.getLogger(__name__)


def task_condition(
    session: Session, user: User, permission: str = "dispatch.read"
) -> ColumnElement[bool]:
    if user.is_superuser:
        return true()
    employee = employee_for(session, user)
    scopes = {
        r.customer_scope
        for r in roles_for(session, user)
        if permission in r.permissions
    }
    if not employee or not scopes:
        return false()
    orders = select(col(SalesOrder.id)).where(order_filter(session, user, permission))
    return or_(
        col(FulfillmentTask.order_id).in_(orders),
        true()
        if "all" in scopes
        else and_(
            true() if scopes & {"own", "department"} else false(),
            col(FulfillmentTask.department_id) == employee.department_id,
        ),
    )


def visible_orders(session: Session, user: User) -> ColumnElement[bool]:
    customer_orders = select(col(SalesOrder.id)).where(order_filter(session, user))
    tasks = select(col(FulfillmentTask.order_id)).where(
        col(FulfillmentTask.kind) == "warehouse", task_condition(session, user)
    )
    return or_(col(SalesOrder.id).in_(customer_orders), col(SalesOrder.id).in_(tasks))


class DeadlineView(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    order_id: uuid.UUID
    warehouse_id: uuid.UUID
    ready_at: datetime
    due_at: datetime
    state: str
    reminder_state: str
    attempts: int
    error: str


class DispatchTaskView(BaseModel):
    id: uuid.UUID | None
    task_id: uuid.UUID
    order_id: uuid.UUID
    order_code: str
    status: str
    warehouse_id: uuid.UUID | None
    ready_at: datetime | None
    due_at: datetime | None
    reminder_state: str | None
    lines: list[FulfillmentLine]


class DispatchTaskPage(BaseModel):
    data: list[DispatchTaskView]
    count: int
    warehouses: list[WarehouseOption]


class NoticeView(BaseModel):
    id: uuid.UUID
    source_type: str
    source_id: uuid.UUID
    order_id: uuid.UUID | None
    order_code: str
    source_code: str = ""
    kind: str
    is_read: bool
    created_at: datetime


@router.get("/dispatch-tasks/", response_model=DispatchTaskPage)
def tasks(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> DispatchTaskPage:
    with read_context(session):
        require(session, user, "dispatch.read")

        conditions = [
            col(FulfillmentTask.kind) == "warehouse",
            task_condition(session, user),
            col(SalesOrder.code).ilike(
                "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            ),
        ]
        query = (
            select(FulfillmentTask, SalesOrder)
            .join(SalesOrder, col(SalesOrder.id) == col(FulfillmentTask.order_id))
            .where(*conditions)
        )
        count = session.exec(select(func.count()).select_from(query.subquery())).one()
        rows = session.exec(
            query.order_by(
                col(FulfillmentTask.created_at).desc(), col(FulfillmentTask.id)
            )
            .offset(offset)
            .limit(limit)
        ).all()
        deadlines = (
            {
                d.task_id: d
                for d in session.exec(
                    select(DispatchDeadline).where(
                        col(DispatchDeadline.task_id).in_([task.id for task, _ in rows])
                    )
                ).all()
            }
            if rows
            else {}
        )
        order_lines = fulfillment_for_orders(session, [order for _, order in rows])
        views = []
        for task, order in rows:
            deadline = deadlines.get(task.id)
            lines = order_lines[order.id]
            done = all(line.remaining == 0 for line in lines)
            state = (
                "cancelled"
                if order.status == "cancelled"
                else "completed"
                if done
                else deadline.state
                if deadline
                else "waiting"
            )
            views.append(
                DispatchTaskView(
                    id=deadline.id if deadline else None,
                    task_id=task.id,
                    order_id=order.id,
                    order_code=order.code,
                    status=state,
                    warehouse_id=deadline.warehouse_id if deadline else None,
                    ready_at=deadline.ready_at if deadline else None,
                    due_at=deadline.due_at if deadline else None,
                    reminder_state=deadline.reminder_state if deadline else None,
                    lines=lines,
                )
            )
        warehouses = session.exec(
            select(Warehouse).where(
                warehouse_filter(session, user, "dispatch.ready"),
                col(Warehouse.is_active).is_(True),
            )
        ).all()
        return DispatchTaskPage(
            data=views,
            count=count,
            warehouses=[
                WarehouseOption(id=w.id, name=f"{w.code} · {w.name}")
                for w in warehouses
            ],
        )


@router.post("/dispatch-tasks/ready", response_model=DeadlineView)
def ready(data: ReadyInput, session: SessionDep, user: CurrentUser) -> DeadlineView:
    order = session.exec(
        select(SalesOrder).where(col(SalesOrder.id) == data.order_id).with_for_update()
    ).first()
    if not order:
        raise HTTPException(404, "订单不存在")
    task = source_access(session, user, order, "dispatch.ready")
    warehouse = warehouse_access(
        session, user, data.warehouse_id, "dispatch.ready", lock=True
    )
    existing = session.exec(
        select(DispatchDeadline).where(col(DispatchDeadline.task_id) == task.id)
    ).first()
    if existing:
        if existing.warehouse_id != warehouse.id:
            raise HTTPException(409, "计时已开始，不能改仓或重置起点")
        return DeadlineView.model_validate(existing, from_attributes=True)
    if order.status != "confirmed" or not warehouse.is_active:
        raise HTTPException(409, "订单或仓库不能进入备货就绪")
    lines = fulfillment_lines(session, order)
    from app.modules.sales.models import SalesOrderLine

    quantities: dict[uuid.UUID, Decimal] = {}
    for line in lines:
        source = session.get(SalesOrderLine, line.order_line_id)
        assert source
        quantities[source.item_id] = (
            quantities.get(source.item_id, Decimal("0")) + line.remaining
        )
    if not any(q > 0 for q in quantities.values()):
        raise HTTPException(409, "订单已经全部发货")
    for item_id, q in quantities.items():
        balance = session.get(StockBalance, (warehouse.id, item_id))
        if q > 0 and (not balance or balance.quantity < q):
            raise HTTPException(409, "备货仓实际库存不足，不能确认全部剩余数量就绪")
    now = get_datetime_utc()
    obj = DispatchDeadline(
        task_id=task.id,
        order_id=order.id,
        warehouse_id=warehouse.id,
        ready_at=now,
        due_at=now + timedelta(hours=12),
        created_by=user.id,
    )
    task.status, task.received_by, task.received_at = (
        "received",
        user.id,
        task.received_at or now,
    )
    session.add(task)
    session.add(obj)
    record(
        session,
        user,
        "dispatch.ready",
        "dispatch_deadline",
        obj.id,
        order.code,
        {},
        {"ready_at": now.isoformat(), "due_at": obj.due_at.isoformat()},
    )
    session.commit()
    session.refresh(obj)
    return DeadlineView.model_validate(obj, from_attributes=True)


def sync_deadline(session: Session, order: SalesOrder) -> None:
    deadline = session.exec(
        select(DispatchDeadline)
        .where(col(DispatchDeadline.order_id) == order.id)
        .with_for_update()
    ).first()
    if deadline:
        deadline.state = (
            "cancelled"
            if order.status == "cancelled"
            else "completed"
            if all(line.remaining == 0 for line in fulfillment_lines(session, order))
            else "active"
        )
        session.add(deadline)


def recipients(session: Session, order: SalesOrder) -> list[uuid.UUID]:
    customer = session.get(Customer, order.customer_id)
    task = session.exec(
        select(FulfillmentTask).where(
            col(FulfillmentTask.order_id) == order.id,
            col(FulfillmentTask.kind) == "warehouse",
        )
    ).first()
    clauses = [col(Employee.id) == customer.sales_employee_id] if customer else []
    if task:
        clauses.append(col(Employee.department_id) == task.department_id)
    return [
        e.id
        for e in session.exec(
            select(Employee)
            .join(User, col(User.id) == col(Employee.user_id))
            .where(
                col(Employee.is_active).is_(True),
                col(User.is_active).is_(True),
                or_(false(), *clauses),
            )
        ).all()
    ]


def add_notices(
    session: Session,
    order: SalesOrder,
    source_type: str,
    source_id: uuid.UUID,
    kind: str,
    key: str,
) -> int:
    people = recipients(session, order)
    if not people:
        raise ValueError("no active recipients")
    for employee in people:
        obj = InboxNotice(
            dedupe_key=f"{key}:{employee}",
            recipient_id=employee,
            source_type=source_type,
            source_id=source_id,
            order_id=order.id,
            kind=kind,
        )
        session.execute(
            insert(InboxNotice)
            .values(**obj.model_dump())
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
        )
    return len(people)


def scan_once(engine: Engine, now: datetime | None = None) -> dict[str, int]:
    """Durable inbox delivery; no external messages. Every worker takes order before job locks."""
    now = now or get_datetime_utc()
    counts = {"events": 0, "reminders": 0, "failed": 0}
    with Session(engine) as session:
        due = [
            (d.id, d.order_id)
            for d in session.exec(
                select(DispatchDeadline)
                .join(SalesOrder, col(SalesOrder.id) == col(DispatchDeadline.order_id))
                .where(
                    col(DispatchDeadline.state) == "active",
                    col(DispatchDeadline.due_at) <= now,
                    col(DispatchDeadline.reminder_state) != "sent",
                )
                .with_for_update(of=SalesOrder, skip_locked=True)
                .order_by(col(DispatchDeadline.attempts), col(DispatchDeadline.due_at))
                .limit(100)
            ).all()
        ]
        events = [
            (e.id, s.order_id)
            for e, s in session.exec(
                select(ShippingEvent, Shipment)
                .join(Shipment, col(Shipment.id) == col(ShippingEvent.shipment_id))
                .join(SalesOrder, col(SalesOrder.id) == col(Shipment.order_id))
                .with_for_update(of=SalesOrder, skip_locked=True)
                .where(col(ShippingEvent.state) != "processed")
                .order_by(col(ShippingEvent.attempts), col(ShippingEvent.created_at))
                .limit(100)
            ).all()
        ]
    for kind, jobs in (("event", events), ("deadline", due)):
        for job_id, order_id in jobs:
            model = ShippingEvent if kind == "event" else DispatchDeadline
            try:
                with Session(engine) as session:
                    order = session.exec(
                        select(SalesOrder)
                        .where(col(SalesOrder.id) == order_id)
                        .with_for_update(skip_locked=True)
                    ).first()
                    if not order:
                        continue
                    job = session.exec(
                        select(model)
                        .where(col(model.id) == job_id)
                        .with_for_update(skip_locked=True)
                        .execution_options(populate_existing=True)
                    ).first()
                    if not isinstance(job, (ShippingEvent, DispatchDeadline)):
                        continue
                    if isinstance(job, ShippingEvent):
                        if job.state == "processed":
                            continue
                        category = (
                            "shipment_confirmed"
                            if job.kind == "confirm"
                            else "shipment_reversed"
                            if job.kind == "reverse"
                            else "logistics_updated"
                        )
                        assert job.shipment_id is not None
                        add_notices(
                            session,
                            order,
                            "shipment",
                            job.shipment_id,
                            category,
                            str(job.id),
                        )
                        job.state = "processed"
                        job.processed_at = now
                        job.attempts += 1
                        job.error = ""
                    else:
                        sync_deadline(session, order)
                        if (
                            job.state != "active"
                            or job.reminder_state == "sent"
                            or job.due_at > now
                        ):
                            session.commit()
                            continue
                        add_notices(
                            session,
                            order,
                            "dispatch_deadline",
                            job.id,
                            "shipment_overdue",
                            str(job.id),
                        )
                        job.reminder_state = "sent"
                        job.attempts += 1
                        job.error = ""
                    session.add(job)
                    session.commit()
                    counts["events" if kind == "event" else "reminders"] += 1
            except Exception:
                counts["failed"] += 1
                with Session(engine) as failed_session:
                    failed_order = failed_session.exec(
                        select(SalesOrder)
                        .where(col(SalesOrder.id) == order_id)
                        .with_for_update(skip_locked=True)
                    ).first()
                    if not failed_order:
                        continue
                    failed = failed_session.exec(
                        select(model).where(col(model.id) == job_id).with_for_update()
                    ).first()
                    if isinstance(failed, (ShippingEvent, DispatchDeadline)) and (
                        failed.state != "processed"
                        if isinstance(failed, ShippingEvent)
                        else failed.reminder_state != "sent"
                    ):
                        failed.attempts += 1
                        failed.error = "处理失败，系统将自动重试"
                        if isinstance(failed, ShippingEvent):
                            failed.state = "failed"
                        else:
                            failed.reminder_state = "failed"
                        failed_session.add(failed)
                        failed_session.commit()
    from app.modules.service_records.notifications import scan_events

    more = scan_events(engine, now)
    counts["events"] += more["events"]
    counts["failed"] += more["failed"]
    return counts


async def run_scanner(engine: Engine) -> None:
    while True:
        try:
            await asyncio.to_thread(scan_once, engine)
        except Exception:
            logger.error("Business notification scan failed; retrying next interval")
        await asyncio.sleep(30)


@router.get("/notices/", response_model=list[NoticeView])
def notices(
    session: SessionDep,
    user: CurrentUser,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[NoticeView]:
    from app.modules.service_records.notifications import notice_filter, source_code

    employee = employee_for(session, user)
    if not employee:
        return []
    rows = session.exec(
        select(InboxNotice, SalesOrder)
        .outerjoin(SalesOrder, col(SalesOrder.id) == col(InboxNotice.order_id))
        .where(
            col(InboxNotice.recipient_id) == employee.id,
            or_(
                and_(
                    col(InboxNotice.source_type).in_(["shipment", "dispatch_deadline"]),
                    visible_orders(session, user),
                ),
                notice_filter(session, user),
            ),
        )
        .order_by(col(InboxNotice.created_at).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        NoticeView(
            **n.model_dump(exclude={"dedupe_key", "recipient_id"}),
            order_code=o.code if o else "",
            source_code=source_code(session, n),
        )
        for n, o in rows
    ]


@router.post("/notices/{notice_id}/read", response_model=NoticeView)
def read_notice(
    notice_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> NoticeView:
    from app.modules.service_records.notifications import notice_filter, source_code

    employee = employee_for(session, user)
    row = session.exec(
        select(InboxNotice, SalesOrder)
        .outerjoin(SalesOrder, col(SalesOrder.id) == col(InboxNotice.order_id))
        .where(
            col(InboxNotice.id) == notice_id,
            col(InboxNotice.recipient_id) == (employee.id if employee else None),
            or_(
                and_(
                    col(InboxNotice.source_type).in_(["shipment", "dispatch_deadline"]),
                    visible_orders(session, user),
                ),
                notice_filter(session, user),
            ),
        )
    ).first()
    if not row:
        raise HTTPException(404, "通知不存在或当前已无业务访问权")
    notice, order = row
    notice.is_read = True
    session.add(notice)
    session.commit()
    session.refresh(notice)
    return NoticeView(
        **notice.model_dump(exclude={"dedupe_key", "recipient_id"}),
        order_code=order.code if order else "",
        source_code=source_code(session, notice),
    )


@router.get(
    "/sales-orders/{order_id}/dispatch-status", response_model=DeadlineView | None
)
def order_deadline(
    order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> DeadlineView | None:
    accessible_order(session, user, order_id)
    obj = session.exec(
        select(DispatchDeadline).where(col(DispatchDeadline.order_id) == order_id)
    ).first()
    return DeadlineView.model_validate(obj, from_attributes=True) if obj else None
