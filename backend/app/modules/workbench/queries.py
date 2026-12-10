"""Fixed authorized read projections. No copied business tables or query language."""

from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    and_,
    case,
    cast,
    false,
    func,
    literal,
    null,
    or_,
    select,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import aliased
from sqlalchemy.sql import Select
from sqlmodel import Session, col

from app.models import User
from app.modules.catalog.models import CatalogItem, ItemCategory
from app.modules.customers.models import Customer
from app.modules.feedback.models import BusinessFeedback
from app.modules.feedback.policy import feedback_filter
from app.modules.finance.models import Expense, FinancialBusiness
from app.modules.finance.policy import business_filter, expense_filter
from app.modules.inventory.models import StockDocument, StockLine, Warehouse
from app.modules.inventory.policy import warehouse_filter
from app.modules.laboratory.models import LabReport, LabRequest
from app.modules.laboratory.policy import internal_filter, lab_filter, report_filter
from app.modules.matters.models import DepartmentMatter
from app.modules.matters.policy import matter_filter
from app.modules.organization.models import Employee
from app.modules.organization.policy import customer_filter, employee_for, roles_for
from app.modules.production.models import WorkOrder
from app.modules.production.policy import work_filter
from app.modules.sales.models import FulfillmentTask, SalesOrder, SalesOrderLine
from app.modules.sales.policy import order_filter, task_filter
from app.modules.service_records.models import ServiceProduct, ServiceRecord
from app.modules.service_records.policy import service_filter
from app.modules.shipping.dispatch import task_condition
from app.modules.shipping.dispatch_models import DispatchDeadline
from app.modules.shipping.logistics_models import Tracking
from app.modules.shipping.models import Shipment, ShipmentLine
from app.modules.shipping.policy import shipment_filter

LABELS = {
    "customers": "客户",
    "catalog": "产品物料",
    "orders": "销售订单",
    "production": "生产工单",
    "stock": "库存单据",
    "shipments": "发货",
    "logistics": "物流",
    "finance": "业务财务",
    "expenses": "费用",
    "services": "技术服务",
    "feedback": "问题需求反馈",
    "lab_requests": "实验申请",
    "lab_reports": "实验报告",
    "matters": "部门事项",
    "department_tasks": "订单部门接收",
    "dispatch": "发货12小时任务",
}


def local_date(value: Any) -> Any:
    return cast(func.timezone("Asia/Shanghai", value), Date)


def project(
    domain: str,
    model: Any,
    code: Any,
    title: Any,
    status: Any,
    at: Any,
    business_date: Any,
    route: Any,
    condition: Any,
    *,
    category: Any = None,
    customer_id: Any = None,
    employee: Any = None,
    product: Any = None,
    todo: Any = None,
    done: Any = None,
    due_date: Any = None,
    due_at: Any = None,
    link_id: Any = None,
) -> tuple[Select[Any], Any, Any]:
    q = (
        select(
            literal(domain).label("domain"),
            col(model.id).label("id"),
            code.label("code"),
            title.label("title"),
            status.label("status"),
            at.label("occurred_at"),
            business_date.label("business_date"),
            (literal(route) if isinstance(route, str) else route).label("route"),
            (link_id if link_id is not None else col(model.id)).label("link_id"),
            (category if category is not None else literal("")).label("category"),
            (customer_id if customer_id is not None else cast(null(), UUID)).label(
                "customer_id"
            ),
            (todo if todo is not None else false()).label("todo"),
            (done if done is not None else false()).label("done"),
            (due_date if due_date is not None else cast(null(), Date)).label(
                "due_date"
            ),
            (
                due_at if due_at is not None else cast(null(), DateTime(timezone=True))
            ).label("due_at"),
        )
        .select_from(model)
        .where(condition)
    )
    return q, employee, product


def sources(
    session: Session, user: User, employee_id: Any = None, item_id: Any = None
) -> dict[str, Select[Any]]:
    permissions = {p for r in roles_for(session, user) for p in r.permissions}

    def has(p: str) -> bool:
        return user.is_superuser or p in permissions

    employee = employee_for(session, user)
    actor = employee.id if employee else None
    user_ids = (
        select(col(Employee.user_id)).where(col(Employee.id) == employee_id)
        if employee_id
        else None
    )
    result = {}

    def add(domain: str, permission: str, args: tuple[Select[Any], Any, Any]) -> None:
        if not has(permission):
            return
        q, people, items = args
        if employee_id:
            q = q.where(people if people is not None else false())
        if item_id:
            q = q.where(items if items is not None else false())
        result[domain] = q

    def creator(model: Any) -> Any:
        return col(model.created_by).in_(user_ids) if user_ids is not None else true()

    order_items = select(col(SalesOrderLine.order_id)).where(
        col(SalesOrderLine.item_id) == item_id
    )
    order_people = col(SalesOrder.sales_employee_id) == employee_id
    order_customer = (
        select(col(SalesOrder.customer_id))
        .where(col(SalesOrder.id) == Shipment.order_id)
        .scalar_subquery()
    )
    add(
        "customers",
        "customers.read",
        project(
            "customers",
            Customer,
            col(Customer.code),
            col(Customer.name),
            case((col(Customer.is_active).is_(True), "active"), else_="inactive"),
            col(Customer.created_at),
            local_date(col(Customer.created_at)),
            "/customers",
            customer_filter(session, user),
            category=col(Customer.category),
            customer_id=col(Customer.id),
            employee=or_(
                col(Customer.sales_employee_id) == employee_id,
                col(Customer.technical_employee_id) == employee_id,
            ),
        ),
    )
    add(
        "catalog",
        "catalog.read",
        project(
            "catalog",
            CatalogItem,
            col(CatalogItem.code),
            col(CatalogItem.name),
            case((col(CatalogItem.is_active).is_(True), "active"), else_="inactive"),
            col(CatalogItem.created_at),
            local_date(col(CatalogItem.created_at)),
            "/catalog",
            true(),
            category=select(col(ItemCategory.name))
            .where(col(ItemCategory.id) == CatalogItem.category_id)
            .scalar_subquery(),
            employee=creator(CatalogItem),
            product=col(CatalogItem.id) == item_id,
        ),
    )
    add(
        "orders",
        "orders.read",
        project(
            "orders",
            SalesOrder,
            col(SalesOrder.code),
            col(SalesOrder.customer_name),
            col(SalesOrder.status),
            col(SalesOrder.created_at),
            col(SalesOrder.order_date),
            "/orders",
            order_filter(session, user),
            customer_id=col(SalesOrder.customer_id),
            employee=order_people,
            product=col(SalesOrder.id).in_(order_items),
            todo=and_(
                col(SalesOrder.status) == "draft",
                order_filter(session, user, "orders.update"),
            ),
            done=and_(
                col(SalesOrder.status) == "confirmed",
                col(SalesOrder.created_by) == user.id,
            ),
        ),
    )
    prod_customer = (
        select(col(SalesOrder.customer_id))
        .join(SalesOrderLine, col(SalesOrderLine.order_id) == SalesOrder.id)
        .where(col(SalesOrderLine.id) == WorkOrder.order_line_id)
        .scalar_subquery()
    )
    add(
        "production",
        "production.read",
        project(
            "production",
            WorkOrder,
            col(WorkOrder.code),
            col(WorkOrder.item_name),
            col(WorkOrder.status),
            col(WorkOrder.created_at),
            col(WorkOrder.start_date),
            "/production",
            work_filter(session, user),
            customer_id=prod_customer,
            employee=col(WorkOrder.owner_id) == employee_id,
            product=col(WorkOrder.item_id) == item_id,
            todo=and_(
                col(WorkOrder.status).in_(
                    ["draft", "released", "in_progress", "partial"]
                ),
                or_(
                    work_filter(session, user, "production.manage"),
                    work_filter(session, user, "production.record"),
                ),
            ),
            done=and_(
                col(WorkOrder.status) == "completed", col(WorkOrder.owner_id) == actor
            ),
            due_date=col(WorkOrder.due_date),
        ),
    )
    warehouses = select(col(Warehouse.id)).where(warehouse_filter(session, user))
    stock_write = or_(
        and_(
            col(StockDocument.kind).in_(
                ["receipt", "finished_receipt", "material_return"]
            ),
            col(StockDocument.warehouse_id).in_(
                select(col(Warehouse.id)).where(
                    warehouse_filter(session, user, "inventory.receipt")
                )
            ),
        ),
        and_(
            col(StockDocument.kind) == "material_issue",
            col(StockDocument.warehouse_id).in_(
                select(col(Warehouse.id)).where(
                    warehouse_filter(session, user, "inventory.issue")
                )
            ),
        ),
        and_(
            col(StockDocument.kind).in_(["adjust_in", "adjust_out"]),
            col(StockDocument.warehouse_id).in_(
                select(col(Warehouse.id)).where(
                    warehouse_filter(session, user, "inventory.adjust")
                )
            ),
        ),
    )
    production_stock_access = and_(
        true() if has("production.read") else false(),
        col(StockDocument.work_order_id).in_(
            select(col(WorkOrder.id)).where(work_filter(session, user))
        ),
    )
    production_stock_ready = col(StockDocument.work_order_id).in_(
        select(col(WorkOrder.id)).where(
            work_filter(session, user),
            col(WorkOrder.status).in_(
                ["released", "in_progress", "partial", "completed"]
            ),
        )
    )
    add(
        "stock",
        "inventory.read",
        project(
            "stock",
            StockDocument,
            col(StockDocument.code),
            col(StockDocument.source_description),
            col(StockDocument.status),
            col(StockDocument.created_at),
            col(StockDocument.business_date),
            case((production_stock_access, "/production"), else_="/inventory"),
            col(StockDocument.warehouse_id).in_(warehouses),
            link_id=case(
                (production_stock_access, col(StockDocument.work_order_id)),
                else_=col(StockDocument.id),
            ),
            category=col(StockDocument.kind),
            employee=creator(StockDocument),
            product=col(StockDocument.id).in_(
                select(col(StockLine.document_id)).where(
                    col(StockLine.item_id) == item_id
                )
            ),
            todo=and_(
                col(StockDocument.status) == "draft",
                stock_write,
                or_(
                    col(StockDocument.work_order_id).is_(None),
                    and_(production_stock_access, production_stock_ready),
                ),
            ),
            done=and_(
                col(StockDocument.status) == "confirmed",
                col(StockDocument.created_by) == user.id,
            ),
        ),
    )
    add(
        "shipments",
        "shipments.read",
        project(
            "shipments",
            Shipment,
            col(Shipment.code),
            col(Shipment.customer_name),
            select(col(StockDocument.status))
            .where(col(StockDocument.id) == Shipment.stock_document_id)
            .scalar_subquery(),
            select(col(StockDocument.created_at))
            .where(col(StockDocument.id) == Shipment.stock_document_id)
            .scalar_subquery(),
            select(col(StockDocument.business_date))
            .where(col(StockDocument.id) == Shipment.stock_document_id)
            .scalar_subquery(),
            "/shipments",
            shipment_filter(session, user),
            customer_id=order_customer,
            employee=col(Shipment.sales_employee_id) == employee_id,
            product=col(Shipment.id).in_(
                select(col(ShipmentLine.shipment_id))
                .join(
                    SalesOrderLine, col(SalesOrderLine.id) == ShipmentLine.order_line_id
                )
                .where(col(SalesOrderLine.item_id) == item_id)
            ),
            todo=and_(
                select(col(StockDocument.status))
                .where(col(StockDocument.id) == Shipment.stock_document_id)
                .scalar_subquery()
                == "draft",
                shipment_filter(session, user, "shipments.confirm"),
            ),
            done=and_(
                select(col(StockDocument.status))
                .where(col(StockDocument.id) == Shipment.stock_document_id)
                .scalar_subquery()
                == "confirmed",
                select(col(StockDocument.created_by))
                .where(col(StockDocument.id) == Shipment.stock_document_id)
                .scalar_subquery()
                == user.id,
            ),
        ),
    )
    tracking_shipments = select(col(Shipment.id)).where(shipment_filter(session, user))
    add(
        "logistics",
        "shipments.read",
        project(
            "logistics",
            Tracking,
            col(Tracking.tracking_number),
            col(Tracking.carrier),
            col(Tracking.status),
            col(Tracking.created_at),
            local_date(col(Tracking.created_at)),
            "/shipments",
            col(Tracking.shipment_id).in_(tracking_shipments),
            link_id=col(Tracking.shipment_id),
            customer_id=select(col(SalesOrder.customer_id))
            .join(Shipment, col(Shipment.order_id) == SalesOrder.id)
            .where(col(Shipment.id) == Tracking.shipment_id)
            .scalar_subquery(),
            employee=creator(Tracking),
            product=col(Tracking.shipment_id).in_(
                select(col(ShipmentLine.shipment_id))
                .join(
                    SalesOrderLine, col(SalesOrderLine.id) == ShipmentLine.order_line_id
                )
                .where(col(SalesOrderLine.item_id) == item_id)
            ),
            done=and_(
                col(Tracking.status) == "delivered", col(Tracking.created_by) == user.id
            ),
        ),
    )
    add(
        "finance",
        "finance.read",
        project(
            "finance",
            FinancialBusiness,
            select(col(Shipment.code))
            .where(col(Shipment.id) == FinancialBusiness.shipment_id)
            .scalar_subquery(),
            select(col(SalesOrder.code))
            .where(col(SalesOrder.id) == FinancialBusiness.order_id)
            .scalar_subquery(),
            col(FinancialBusiness.status),
            col(FinancialBusiness.created_at),
            local_date(col(FinancialBusiness.created_at)),
            "/finance",
            business_filter(session, user),
            link_id=col(FinancialBusiness.id),
            customer_id=select(col(SalesOrder.customer_id))
            .where(col(SalesOrder.id) == FinancialBusiness.order_id)
            .scalar_subquery(),
            employee=col(FinancialBusiness.confirmed_by).in_(user_ids)
            if user_ids is not None
            else true(),
            product=col(FinancialBusiness.order_id).in_(order_items),
            todo=and_(
                col(FinancialBusiness.status) == "pending",
                business_filter(session, user, "finance.confirm"),
            ),
            done=and_(
                col(FinancialBusiness.status) == "confirmed",
                col(FinancialBusiness.confirmed_by) == user.id,
            ),
        ),
    )
    add(
        "expenses",
        "expenses.read",
        project(
            "expenses",
            Expense,
            col(Expense.code),
            col(Expense.category),
            col(Expense.status),
            col(Expense.created_at),
            col(Expense.occurred_on),
            "/finance",
            expense_filter(session, user),
            category=col(Expense.category),
            customer_id=col(Expense.customer_id),
            employee=col(Expense.handler_id) == employee_id,
            todo=and_(
                col(Expense.status) == "draft",
                expense_filter(session, user, "expenses.confirm"),
            ),
            done=and_(
                col(Expense.status) == "confirmed", col(Expense.handler_id) == actor
            ),
        ),
    )
    add(
        "services",
        "services.read",
        project(
            "services",
            ServiceRecord,
            col(ServiceRecord.code),
            col(ServiceRecord.purpose),
            col(ServiceRecord.status),
            col(ServiceRecord.created_at),
            col(ServiceRecord.service_date),
            "/services",
            service_filter(session, user),
            category=col(ServiceRecord.mode),
            customer_id=col(ServiceRecord.customer_id),
            employee=or_(
                col(ServiceRecord.technical_employee_id) == employee_id,
                col(ServiceRecord.sales_employee_id) == employee_id,
            ),
            product=col(ServiceRecord.id).in_(
                select(col(ServiceProduct.service_id)).where(
                    col(ServiceProduct.item_id) == item_id
                )
            ),
            todo=and_(
                col(ServiceRecord.status) == "draft",
                service_filter(session, user, "services.update"),
            ),
            done=and_(
                col(ServiceRecord.status) == "submitted",
                col(ServiceRecord.technical_employee_id) == actor,
            ),
        ),
    )
    fb_todo = or_(
        and_(
            col(BusinessFeedback.status) == "submitted",
            feedback_filter(session, user, "feedback.receive"),
        ),
        and_(
            col(BusinessFeedback.status) == "received",
            feedback_filter(session, user, "feedback.assign"),
        ),
        and_(
            col(BusinessFeedback.status).in_(["assigned", "processing"]),
            feedback_filter(session, user, "feedback.work"),
        ),
        and_(
            col(BusinessFeedback.status) == "resolved",
            feedback_filter(session, user, "feedback.close"),
        ),
    )
    add(
        "feedback",
        "feedback.read",
        project(
            "feedback",
            BusinessFeedback,
            col(BusinessFeedback.code),
            col(BusinessFeedback.title),
            col(BusinessFeedback.status),
            col(BusinessFeedback.created_at),
            local_date(col(BusinessFeedback.created_at)),
            "/feedback",
            feedback_filter(session, user),
            category=col(BusinessFeedback.category),
            customer_id=col(BusinessFeedback.customer_id),
            employee=or_(
                col(BusinessFeedback.creator_id) == employee_id,
                col(BusinessFeedback.assignee_id) == employee_id,
            ),
            product=cast(BusinessFeedback.products, JSONB).contains(
                [{"id": str(item_id)}]
            ),
            todo=fb_todo,
            done=and_(
                col(BusinessFeedback.status).in_(["resolved", "closed"]),
                col(BusinessFeedback.assignee_id) == actor,
            ),
        ),
    )
    lab_todo = or_(
        and_(
            col(LabRequest.status) == "submitted",
            lab_filter(session, user, "lab.receive"),
        ),
        and_(
            col(LabRequest.status) == "received",
            lab_filter(session, user, "lab.assign"),
        ),
        and_(
            col(LabRequest.status).in_(["assigned", "processing"]),
            lab_filter(session, user, "lab.work"),
        ),
        and_(
            col(LabRequest.status) == "execution_completed",
            lab_filter(session, user, "lab.report"),
        ),
    )
    add(
        "lab_requests",
        "lab.read",
        project(
            "lab_requests",
            LabRequest,
            col(LabRequest.code),
            col(LabRequest.name),
            col(LabRequest.status),
            col(LabRequest.created_at),
            local_date(col(LabRequest.created_at)),
            "/laboratory",
            lab_filter(session, user),
            customer_id=col(LabRequest.customer_id),
            employee=or_(
                col(LabRequest.applicant_id) == employee_id,
                col(LabRequest.assignee_id) == employee_id,
            ),
            product=cast(LabRequest.products, JSONB).contains([{"id": str(item_id)}]),
            todo=lab_todo,
            done=and_(
                col(LabRequest.status).in_(["execution_completed", "report_published"]),
                col(LabRequest.assignee_id) == actor,
            ),
            due_date=col(LabRequest.planned_date),
        ),
    )

    def report_scope(permission: str) -> Any:
        return col(LabReport.lab_id).in_(
            select(col(LabRequest.id)).where(
                lab_filter(session, user), internal_filter(session, user, permission)
            )
        )

    newer_report = aliased(LabReport)
    latest_report = (
        ~select(col(newer_report.id))
        .where(
            col(newer_report.lab_id) == col(LabReport.lab_id),
            col(newer_report.version) > col(LabReport.version),
        )
        .exists()
    )
    add(
        "lab_reports",
        "lab.read",
        project(
            "lab_reports",
            LabReport,
            col(LabReport.code),
            col(LabReport.name),
            col(LabReport.status),
            col(LabReport.created_at),
            col(LabReport.report_date),
            "/laboratory",
            report_filter(session, user),
            customer_id=select(col(LabRequest.customer_id))
            .where(col(LabRequest.id) == LabReport.lab_id)
            .scalar_subquery(),
            employee=col(LabReport.compiler_id) == employee_id,
            product=col(LabReport.lab_id).in_(
                select(col(LabRequest.id)).where(
                    cast(LabRequest.products, JSONB).contains([{"id": str(item_id)}])
                )
            ),
            todo=and_(
                latest_report,
                or_(
                    and_(col(LabReport.status) == "draft", report_scope("lab.confirm")),
                    and_(
                        col(LabReport.status) == "confirmed",
                        report_scope("lab.publish"),
                    ),
                ),
            ),
            done=and_(
                col(LabReport.status) == "published",
                col(LabReport.published_by) == user.id,
            ),
        ),
    )
    add(
        "matters",
        "matters.read",
        project(
            "matters",
            DepartmentMatter,
            col(DepartmentMatter.code),
            col(DepartmentMatter.title),
            col(DepartmentMatter.status),
            col(DepartmentMatter.created_at),
            local_date(col(DepartmentMatter.created_at)),
            "/matters",
            matter_filter(session, user),
            category=col(DepartmentMatter.kind),
            employee=or_(
                col(DepartmentMatter.creator_id) == employee_id,
                col(DepartmentMatter.assignee_id) == employee_id,
            ),
            todo=or_(
                and_(
                    col(DepartmentMatter.status) == "draft",
                    matter_filter(session, user, "matters.update"),
                ),
                and_(
                    col(DepartmentMatter.status) == "submitted",
                    matter_filter(session, user, "matters.receive"),
                ),
                and_(
                    col(DepartmentMatter.status).in_(["received", "processing"]),
                    matter_filter(session, user, "matters.work"),
                ),
            ),
            done=and_(
                col(DepartmentMatter.status) == "completed",
                col(DepartmentMatter.assignee_id) == actor,
            ),
            due_date=col(DepartmentMatter.requested_date),
        ),
    )
    add(
        "department_tasks",
        "tasks.read",
        project(
            "department_tasks",
            FulfillmentTask,
            select(col(SalesOrder.code))
            .where(col(SalesOrder.id) == FulfillmentTask.order_id)
            .scalar_subquery(),
            literal("订单需求接收，不代表实际生产或发货完成"),
            col(FulfillmentTask.status),
            col(FulfillmentTask.created_at),
            local_date(col(FulfillmentTask.created_at)),
            "/department-tasks",
            task_filter(session, user),
            category=col(FulfillmentTask.kind),
            customer_id=select(col(SalesOrder.customer_id))
            .where(col(SalesOrder.id) == FulfillmentTask.order_id)
            .scalar_subquery(),
            employee=col(FulfillmentTask.received_by).in_(user_ids)
            if user_ids is not None
            else true(),
            product=col(FulfillmentTask.order_id).in_(order_items),
            todo=col(FulfillmentTask.status) == "pending"
            if has("tasks.receive")
            else false(),
            done=and_(
                col(FulfillmentTask.status) == "received",
                col(FulfillmentTask.received_by) == user.id,
            ),
        ),
    )
    deadline_task = select(col(FulfillmentTask.id)).where(task_condition(session, user))
    add(
        "dispatch",
        "dispatch.read",
        project(
            "dispatch",
            DispatchDeadline,
            select(col(SalesOrder.code))
            .where(col(SalesOrder.id) == DispatchDeadline.order_id)
            .scalar_subquery(),
            literal("明确备货就绪后的真实12小时计时"),
            col(DispatchDeadline.state),
            col(DispatchDeadline.ready_at),
            local_date(col(DispatchDeadline.ready_at)),
            "/dispatch-tasks",
            col(DispatchDeadline.task_id).in_(deadline_task),
            link_id=col(DispatchDeadline.order_id),
            customer_id=select(col(SalesOrder.customer_id))
            .where(col(SalesOrder.id) == DispatchDeadline.order_id)
            .scalar_subquery(),
            employee=col(DispatchDeadline.created_by).in_(user_ids)
            if user_ids is not None
            else true(),
            product=col(DispatchDeadline.order_id).in_(order_items),
            todo=col(DispatchDeadline.state) == "active",
            done=and_(
                col(DispatchDeadline.state) == "completed",
                col(DispatchDeadline.created_by) == user.id,
            ),
            due_at=col(DispatchDeadline.due_at),
        ),
    )
    return result
