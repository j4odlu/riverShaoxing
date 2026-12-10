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
from app.modules.laboratory.models import LabReport, LabRequest
from app.modules.laboratory.policy import lab_filter, report_filter
from app.modules.matters.models import DepartmentMatter
from app.modules.matters.policy import matter_filter
from app.modules.organization.models import Employee
from app.modules.service_records.models import ServiceRecord
from app.modules.service_records.policy import service_filter
from app.modules.shipping.dispatch_models import InboxNotice
from app.modules.shipping.models import ShippingEvent


def notice_filter(session: Session, user: User) -> ColumnElement[bool]:
    records = select(col(ServiceRecord.id)).where(service_filter(session, user))
    feedback = select(col(BusinessFeedback.id)).where(feedback_filter(session, user))
    requests = select(col(LabRequest.id)).where(lab_filter(session, user))
    reports = select(col(LabReport.id)).where(report_filter(session, user))
    matters = select(col(DepartmentMatter.id)).where(matter_filter(session, user))
    return or_(
        and_(
            col(InboxNotice.source_type) == "matter",
            col(InboxNotice.source_id).in_(matters),
        ),
        and_(
            col(InboxNotice.source_type) == "lab_request",
            col(InboxNotice.source_id).in_(requests),
        ),
        and_(
            col(InboxNotice.source_type) == "lab_report",
            col(InboxNotice.source_id).in_(reports),
        ),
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
) -> (
    ServiceRecord | BusinessFeedback | LabRequest | LabReport | DepartmentMatter | None
):
    if kind == "service_record":
        return session.get(ServiceRecord, source_id)
    if kind == "feedback":
        return session.get(BusinessFeedback, source_id)
    if kind == "lab_request":
        return session.get(LabRequest, source_id)
    if kind == "lab_report":
        return session.get(LabReport, source_id)
    if kind == "matter":
        return session.get(DepartmentMatter, source_id)
    return None


def scan_events(engine: Engine, now: datetime) -> dict[str, int]:
    counts = {"events": 0, "failed": 0}
    with Session(engine) as session:
        candidates = [
            (event.id, customer.id, "customer")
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
                .outerjoin(
                    LabReport,
                    and_(
                        col(ShippingEvent.source_type) == "lab_report",
                        col(LabReport.id) == col(ShippingEvent.source_id),
                    ),
                )
                .outerjoin(
                    LabRequest,
                    or_(
                        and_(
                            col(ShippingEvent.source_type) == "lab_request",
                            col(LabRequest.id) == col(ShippingEvent.source_id),
                        ),
                        and_(
                            col(ShippingEvent.source_type) == "lab_report",
                            col(LabRequest.id) == col(LabReport.lab_id),
                        ),
                    ),
                )
                .join(
                    Customer,
                    or_(
                        col(Customer.id) == col(ServiceRecord.customer_id),
                        col(Customer.id) == col(BusinessFeedback.customer_id),
                        col(Customer.id) == col(LabRequest.customer_id),
                    ),
                )
                .where(
                    col(ShippingEvent.source_type).in_(
                        ["service_record", "feedback", "lab_request", "lab_report"]
                    ),
                    col(ShippingEvent.state) != "processed",
                )
                .order_by(col(ShippingEvent.attempts), col(ShippingEvent.created_at))
                .with_for_update(of=Customer, skip_locked=True)
                .limit(100)
            ).all()
        ]
        candidates.extend(
            (event.id, matter.id, "matter")
            for event, matter in session.exec(
                select(ShippingEvent, DepartmentMatter)
                .join(
                    DepartmentMatter,
                    col(DepartmentMatter.id) == col(ShippingEvent.source_id),
                )
                .where(
                    col(ShippingEvent.source_type) == "matter",
                    col(ShippingEvent.state) != "processed",
                )
                .order_by(col(ShippingEvent.attempts), col(ShippingEvent.created_at))
                .with_for_update(of=DepartmentMatter, skip_locked=True)
                .limit(100)
            ).all()
        )
    for event_id, root_id, root_kind in candidates:
        root_model = DepartmentMatter if root_kind == "matter" else Customer
        try:
            with Session(engine) as session:
                root = session.exec(
                    select(root_model)
                    .where(col(root_model.id) == root_id)
                    .with_for_update(skip_locked=True)
                ).first()
                if not root:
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
                if not record:
                    raise ValueError("invalid source")
                if record.status in ("draft", "cancelled"):
                    event.state = "processed"
                    event.processed_at = now
                    event.error = "来源当前状态不再需要通知"
                    session.add(event)
                    session.commit()
                    counts["events"] += 1
                    continue
                if isinstance(record, LabReport) and record.status != "published":
                    raise ValueError("report not published")
                recipients = []
                if isinstance(root, Customer):
                    recipients = [root.sales_employee_id, root.technical_employee_id]
                elif isinstance(record, DepartmentMatter):
                    recipients = [record.creator_id]
                    if record.assignee_id:
                        recipients.append(record.assignee_id)
                    recipients.extend(
                        session.exec(
                            select(col(Employee.id)).where(
                                col(Employee.department_id) == record.department_id
                            )
                        ).all()
                    )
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
                if isinstance(record, (LabRequest, LabReport)):
                    lab = (
                        record
                        if isinstance(record, LabRequest)
                        else session.get(LabRequest, record.lab_id)
                    )
                    if not lab:
                        raise ValueError("missing lab source")
                    if lab.assignee_id:
                        recipients.append(lab.assignee_id)
                    if isinstance(record, LabRequest) and lab.lab_department_id:
                        recipients.extend(
                            session.exec(
                                select(col(Employee.id)).where(
                                    col(Employee.department_id) == lab.lab_department_id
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
                    if isinstance(record, ServiceRecord):
                        scope = service_filter(session, account)
                    elif isinstance(record, BusinessFeedback):
                        scope = feedback_filter(session, account)
                    elif isinstance(record, LabRequest):
                        scope = lab_filter(session, account)
                    elif isinstance(record, DepartmentMatter):
                        scope = matter_filter(session, account)
                    else:
                        scope = report_filter(session, account)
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
                        order_id=getattr(record, "order_id", None),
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
                root = session.exec(
                    select(root_model)
                    .where(col(root_model.id) == root_id)
                    .with_for_update(skip_locked=True)
                ).first()
                if not root:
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
