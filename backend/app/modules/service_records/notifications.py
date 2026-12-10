from datetime import datetime

from sqlalchemy import and_, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.models import User
from app.modules.customers.models import Customer
from app.modules.feedback.models import BusinessFeedback
from app.modules.feedback.policy import feedback_filter
from app.modules.organization.models import Employee
from app.modules.service_records.models import ServiceRecord
from app.modules.service_records.policy import service_filter
from app.modules.shipping.dispatch_models import InboxNotice
from app.modules.shipping.models import ShippingEvent


def notice_filter(session: Session, user: User) -> ColumnElement[bool]:
    records = select(col(ServiceRecord.id)).where(service_filter(session, user))
    feedback = select(col(BusinessFeedback.id)).where(feedback_filter(session, user))
    return or_(
        and_(
            col(InboxNotice.source_type) == "service_record",
            col(InboxNotice.source_id).in_(records),
        ),
        and_(
            col(InboxNotice.source_type) == "feedback",
            col(InboxNotice.source_id).in_(feedback),
        ),
    )


def source_code(session: Session, notice: InboxNotice) -> str:
    obj = get_source(session, notice.source_type, notice.source_id)
    return obj.code if obj else ""


def get_source(
    session: Session, kind: str, source_id: object
) -> ServiceRecord | BusinessFeedback | None:
    if kind == "service_record":
        return session.get(ServiceRecord, source_id)
    if kind == "feedback":
        return session.get(BusinessFeedback, source_id)
    return None


def scan_events(engine: Engine, now: datetime) -> dict[str, int]:
    counts = {"events": 0, "failed": 0}
    with Session(engine) as session:
        candidates = [
            (event.id, customer.id)
            for event, customer in session.exec(
                select(ShippingEvent, Customer)
                .outerjoin(
                    ServiceRecord,
                    and_(
                        col(ShippingEvent.source_type) == "service_record",
                        col(ServiceRecord.id) == col(ShippingEvent.source_id),
                    ),
                )
                .outerjoin(
                    BusinessFeedback,
                    and_(
                        col(ShippingEvent.source_type) == "feedback",
                        col(BusinessFeedback.id) == col(ShippingEvent.source_id),
                    ),
                )
                .join(
                    Customer,
                    or_(
                        col(Customer.id) == col(ServiceRecord.customer_id),
                        col(Customer.id) == col(BusinessFeedback.customer_id),
                    ),
                )
                .where(
                    col(ShippingEvent.source_type).in_(["service_record", "feedback"]),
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
                record = get_source(session, event.source_type, event.source_id)
                if not record or record.status in ("draft", "cancelled"):
                    raise ValueError("invalid source state")
                recipients = [
                    customer.sales_employee_id,
                    customer.technical_employee_id,
                ]
                if isinstance(record, BusinessFeedback):
                    if record.assignee_id:
                        recipients.append(record.assignee_id)
                    if record.office_department_id:
                        recipients.extend(
                            session.exec(
                                select(col(Employee.id)).where(
                                    col(Employee.department_id)
                                    == record.office_department_id
                                )
                            ).all()
                        )
                people = session.exec(
                    select(Employee)
                    .join(User, col(User.id) == col(Employee.user_id))
                    .where(
                        col(Employee.id).in_(recipients),
                        col(Employee.is_active).is_(True),
                        col(User.is_active).is_(True),
                    )
                ).all()
                authorized = []
                for person in people:
                    account = session.get(User, person.user_id)
                    if not account:
                        continue
                    scope = (
                        service_filter(session, account)
                        if isinstance(record, ServiceRecord)
                        else feedback_filter(session, account)
                    )
                    if session.exec(
                        select(type(record)).where(
                            col(type(record).id) == record.id, scope
                        )
                    ).first():
                        authorized.append(person)
                people = authorized
                if not people:
                    raise ValueError("no active recipients")
                for person in people:
                    notice = InboxNotice(
                        dedupe_key=f"{event.id}:{person.id}",
                        recipient_id=person.id,
                        source_type=event.source_type,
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
