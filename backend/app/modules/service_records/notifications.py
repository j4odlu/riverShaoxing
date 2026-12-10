from datetime import datetime

from sqlalchemy import and_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.customers.models import Customer
from app.modules.organization.models import Employee
from app.modules.service_records.models import ServiceRecord
from app.modules.service_records.policy import service_filter
from app.modules.shipping.dispatch_models import InboxNotice
from app.modules.shipping.models import ShippingEvent


def notice_filter(session: Session, user: User) -> ColumnElement[bool]:
    records = select(col(ServiceRecord.id)).where(service_filter(session, user))
    return and_(
        col(InboxNotice.source_type) == "service_record",
        col(InboxNotice.source_id).in_(records),
    )


def source_code(session: Session, notice: InboxNotice) -> str:
    obj = (
        session.get(ServiceRecord, notice.source_id)
        if notice.source_type == "service_record"
        else None
    )
    return obj.code if obj else ""


def scan_events(engine: Engine, now: datetime) -> dict[str, int]:
    counts = {"events": 0, "failed": 0}
    with Session(engine) as session:
        candidates = [
            (event.id, record.customer_id)
            for event, record in session.exec(
                select(ShippingEvent, ServiceRecord)
                .join(
                    ServiceRecord, col(ServiceRecord.id) == col(ShippingEvent.source_id)
                )
                .join(Customer, col(Customer.id) == col(ServiceRecord.customer_id))
                .where(
                    col(ShippingEvent.source_type) == "service_record",
                    col(ShippingEvent.state) != "processed",
                )
                .order_by(col(ShippingEvent.attempts), col(ShippingEvent.created_at))
                .with_for_update(of=Customer, skip_locked=True)
                .limit(100)
            ).all()
        ]
    for event_id, customer_id in candidates:
        try:
            with Session(engine) as session:
                customer = session.exec(
                    select(Customer)
                    .where(col(Customer.id) == customer_id)
                    .with_for_update(skip_locked=True)
                ).first()
                if not customer:
                    continue
                event = session.exec(
                    select(ShippingEvent)
                    .where(col(ShippingEvent.id) == event_id)
                    .with_for_update(skip_locked=True)
                    .execution_options(populate_existing=True)
                ).first()
                if not event or event.state == "processed":
                    continue
                record = session.get(ServiceRecord, event.source_id)
                if not record or record.status != "submitted":
                    raise ValueError("invalid source state")
                people = session.exec(
                    select(Employee)
                    .join(User, col(User.id) == col(Employee.user_id))
                    .where(
                        col(Employee.id).in_(
                            [customer.sales_employee_id, customer.technical_employee_id]
                        ),
                        col(Employee.is_active).is_(True),
                        col(User.is_active).is_(True),
                    )
                ).all()
                if not people:
                    raise ValueError("no active recipients")
                for person in people:
                    notice = InboxNotice(
                        dedupe_key=f"{event.id}:{person.id}",
                        recipient_id=person.id,
                        source_type="service_record",
                        source_id=record.id,
                        order_id=record.order_id,
                        kind=event.kind,
                    )
                    session.execute(
                        insert(InboxNotice)
                        .values(**notice.model_dump())
                        .on_conflict_do_nothing(index_elements=["dedupe_key"])
                    )
                event.state = "processed"
                event.processed_at = now
                event.attempts += 1
                event.error = ""
                session.add(event)
                session.commit()
                counts["events"] += 1
        except Exception:
            counts["failed"] += 1
            with Session(engine) as session:
                customer = session.exec(
                    select(Customer)
                    .where(col(Customer.id) == customer_id)
                    .with_for_update(skip_locked=True)
                ).first()
                if not customer:
                    continue
                event = session.exec(
                    select(ShippingEvent)
                    .where(col(ShippingEvent.id) == event_id)
                    .with_for_update()
                ).first()
                if event and event.state != "processed":
                    event.state = "failed"
                    event.attempts += 1
                    event.error = "处理失败，系统将自动重试"
                    session.add(event)
                    session.commit()
    return counts
