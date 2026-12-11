import csv
import io
import uuid
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import case, func, or_, true
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.customers.models import Customer
from app.modules.finance import service
from app.modules.finance.models import (
    Expense,
    ExpenseCreate,
    FinancialAllocation,
    FinancialBusiness,
    Payment,
    PaymentCreate,
)
from app.modules.finance.policy import (
    business_access,
    business_filter,
    expense_access,
    expense_filter,
    payment_filter,
)
from app.modules.inventory.models import StockLine
from app.modules.organization.models import Department, Employee
from app.modules.organization.policy import (
    customer_filter,
    employee_for,
    require,
    roles_for,
)
from app.modules.organization.read_context import read_context
from app.modules.production.models import WorkOrder
from app.modules.sales.models import OrderAction, SalesOrder, SalesOrderLine
from app.modules.sales.policy import accessible_order, order_filter
from app.modules.shipping.models import Shipment, ShipmentLine

router = APIRouter(tags=["finance"])


class AllocationView(BaseModel):
    item_code: str
    item_name: str
    unit_name: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal


class BusinessView(BaseModel):
    id: uuid.UUID
    shipment_id: uuid.UUID
    shipment_code: str
    order_id: uuid.UUID
    order_code: str
    customer_name: str
    order_amount: Decimal
    amount: Decimal
    currency: str
    status: str
    paid: Decimal
    outstanding: Decimal
    version: int
    created_at: datetime
    confirmed_at: datetime | None
    policy: str
    lines: list[AllocationView]


class BusinessPage(BaseModel):
    data: list[BusinessView]
    count: int


class ExpenseView(BaseModel):
    id: uuid.UUID
    code: str
    category: str
    occurred_on: date
    amount: Decimal
    currency: str
    department_id: uuid.UUID
    department_name: str
    handler_id: uuid.UUID
    handler_name: str
    counterparty: str
    notes: str
    customer_id: uuid.UUID | None
    order_id: uuid.UUID | None
    work_order_id: uuid.UUID | None
    status: str
    created_at: datetime
    confirmed_at: datetime | None
    version: int
    paid: Decimal
    outstanding: Decimal


class ExpensePage(BaseModel):
    data: list[ExpenseView]
    count: int


class PaymentView(BaseModel):
    id: uuid.UUID
    code: str
    business_id: uuid.UUID | None
    expense_id: uuid.UUID | None
    direction: str
    amount: Decimal
    currency: str
    paid_on: date
    method: str
    counterparty: str
    notes: str
    status: str
    handler_id: uuid.UUID
    created_at: datetime
    confirmed_at: datetime | None
    version: int
    reversal_of: uuid.UUID | None
    is_reversed: bool


class PaymentPage(BaseModel):
    data: list[PaymentView]
    count: int


def confirmed_totals(
    session: SessionDep, ids: list[uuid.UUID], expense: bool = False
) -> dict[uuid.UUID, Decimal]:
    if not ids:
        return {}
    key = col(Payment.expense_id) if expense else col(Payment.business_id)
    amount = case(
        (col(Payment.reversal_of).is_(None), col(Payment.amount)),
        else_=-col(Payment.amount),
    )
    return {
        k: v
        for k, v in session.exec(
            select(key, func.sum(amount))
            .where(key.in_(ids), col(Payment.status) == "confirmed")
            .group_by(key)
        ).all()
        if k is not None
    }


def business_views(
    session: SessionDep, rows: Sequence[FinancialBusiness]
) -> list[BusinessView]:
    if not rows:
        return []
    shipments = {
        s.id: s.code
        for s in session.exec(
            select(Shipment).where(col(Shipment.id).in_({r.shipment_id for r in rows}))
        ).all()
    }
    orders = {
        o.id: o
        for o in session.exec(
            select(SalesOrder).where(col(SalesOrder.id).in_({r.order_id for r in rows}))
        ).all()
    }
    paid = confirmed_totals(session, [r.id for r in rows])
    lines = session.exec(
        select(FinancialAllocation, ShipmentLine, StockLine, SalesOrderLine)
        .join(
            ShipmentLine,
            col(ShipmentLine.id) == col(FinancialAllocation.shipment_line_id),
        )
        .join(StockLine, col(StockLine.id) == col(ShipmentLine.stock_line_id))
        .join(
            SalesOrderLine,
            col(SalesOrderLine.id) == col(FinancialAllocation.order_line_id),
        )
        .where(col(FinancialAllocation.business_id).in_([r.id for r in rows]))
    ).all()
    allocations: dict[uuid.UUID, list[AllocationView]] = {r.id: [] for r in rows}
    for a, _, stock, order in lines:
        allocations[a.business_id].append(
            AllocationView(
                item_code=stock.item_code,
                item_name=stock.item_name,
                unit_name=stock.unit_name,
                quantity=stock.quantity,
                unit_price=order.unit_price,
                amount=a.amount,
            )
        )
    return [
        BusinessView(
            **r.model_dump(),
            shipment_code=shipments[r.shipment_id],
            order_code=orders[r.order_id].code,
            customer_name=orders[r.order_id].customer_name,
            order_amount=orders[r.order_id].total_amount,
            paid=paid.get(r.id, Decimal("0")),
            outstanding=r.amount - paid.get(r.id, Decimal("0"))
            if r.status == "confirmed"
            else Decimal("0"),
            lines=allocations[r.id],
        )
        for r in rows
    ]


def business_view(session: SessionDep, obj: FinancialBusiness) -> BusinessView:
    return business_views(session, [obj])[0]


def expense_views(session: SessionDep, rows: Sequence[Expense]) -> list[ExpenseView]:
    if not rows:
        return []
    departments = {
        d.id: d.name
        for d in session.exec(
            select(Department).where(
                col(Department.id).in_({r.department_id for r in rows})
            )
        ).all()
    }
    employees = {
        e.id: e.name
        for e in session.exec(
            select(Employee).where(col(Employee.id).in_({r.handler_id for r in rows}))
        ).all()
    }
    paid = confirmed_totals(session, [r.id for r in rows], True)
    return [
        ExpenseView(
            **r.model_dump(),
            department_name=departments.get(r.department_id, "历史部门"),
            handler_name=employees.get(r.handler_id, "历史员工"),
            paid=paid.get(r.id, Decimal("0")),
            outstanding=r.amount - paid.get(r.id, Decimal("0"))
            if r.status == "confirmed"
            else Decimal("0"),
        )
        for r in rows
    ]


def expense_view(session: SessionDep, obj: Expense) -> ExpenseView:
    return expense_views(session, [obj])[0]


def payment_views(session: SessionDep, rows: Sequence[Payment]) -> list[PaymentView]:
    if not rows:
        return []
    reversed_ids = set(
        session.exec(
            select(col(Payment.reversal_of)).where(
                col(Payment.reversal_of).in_([r.id for r in rows])
            )
        ).all()
    )
    return [
        PaymentView(**r.model_dump(), is_reversed=r.id in reversed_ids) for r in rows
    ]


def payment_view(session: SessionDep, obj: Payment) -> PaymentView:
    return payment_views(session, [obj])[0]


@router.get("/finance/business/", response_model=BusinessPage)
def business_records(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    customer_id: uuid.UUID | None = None,
    status: Literal["pending", "confirmed", "cancelled"] | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> BusinessPage:
    with read_context(session):
        require(session, user, "finance.read")
        conditions = [business_filter(session, user)]
        if customer_id:
            conditions.append(col(SalesOrder.customer_id) == customer_id)
        if status:
            conditions.append(col(FinancialBusiness.status) == status)
        if search:
            conditions.append(
                or_(
                    col(Shipment.code).ilike(
                        "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                    ),
                    col(SalesOrder.code).ilike(
                        "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                    ),
                )
            )
        query = (
            select(FinancialBusiness)
            .join(Shipment, col(Shipment.id) == col(FinancialBusiness.shipment_id))
            .join(SalesOrder, col(SalesOrder.id) == col(FinancialBusiness.order_id))
            .where(*conditions)
        )
        count = session.exec(select(func.count()).select_from(query.subquery())).one()
        rows = session.exec(
            query.order_by(col(FinancialBusiness.created_at).desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return BusinessPage(data=business_views(session, rows), count=count)


@router.get("/finance/business/{business_id}", response_model=BusinessView)
def business_detail(
    business_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> BusinessView:
    return business_view(session, business_access(session, user, business_id))


@router.post("/finance/business/{business_id}/confirm", response_model=BusinessView)
def confirm_business(
    business_id: uuid.UUID, data: OrderAction, session: SessionDep, user: CurrentUser
) -> BusinessView:
    return business_view(
        session, service.confirm_business(session, user, business_id, data)
    )


@router.get("/finance/expenses/", response_model=ExpensePage)
def expenses(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> ExpensePage:
    with read_context(session):
        require(session, user, "expenses.read")
        clauses = [
            expense_filter(session, user),
            col(Expense.code).ilike(
                "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            ),
        ]
        count = session.exec(
            select(func.count()).select_from(Expense).where(*clauses)
        ).one()
        rows = session.exec(
            select(Expense)
            .where(*clauses)
            .order_by(col(Expense.created_at).desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return ExpensePage(data=expense_views(session, rows), count=count)


@router.post("/finance/expenses/", response_model=ExpenseView)
def create_expense(
    data: ExpenseCreate, session: SessionDep, user: CurrentUser
) -> ExpenseView:
    return expense_view(session, service.create_expense(session, user, data))


@router.get("/finance/expenses/{expense_id}", response_model=ExpenseView)
def expense_detail(
    expense_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> ExpenseView:
    return expense_view(session, expense_access(session, user, expense_id))


@router.post("/finance/expenses/{expense_id}/{action}", response_model=ExpenseView)
def expense_action(
    expense_id: uuid.UUID,
    action: Literal["confirm", "cancel"],
    data: OrderAction,
    session: SessionDep,
    user: CurrentUser,
) -> ExpenseView:
    return expense_view(
        session, service.change_expense(session, user, expense_id, action, data)
    )


def require_payment_read(session: SessionDep, user: CurrentUser) -> None:
    require(session, user, "finance.read")


@router.get("/finance/payments/", response_model=PaymentPage)
def payments(
    session: SessionDep,
    user: CurrentUser,
    business_id: uuid.UUID | None = None,
    expense_id: uuid.UUID | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> PaymentPage:
    with read_context(session):
        require_payment_read(session, user)
        clauses = [payment_filter(session, user)]
        if business_id:
            clauses.append(col(Payment.business_id) == business_id)
        if expense_id:
            clauses.append(col(Payment.expense_id) == expense_id)
        count = session.exec(
            select(func.count()).select_from(Payment).where(*clauses)
        ).one()
        rows = session.exec(
            select(Payment)
            .where(*clauses)
            .order_by(col(Payment.created_at).desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return PaymentPage(data=payment_views(session, rows), count=count)


@router.post("/finance/payments/", response_model=PaymentView)
def create_payment(
    data: PaymentCreate, session: SessionDep, user: CurrentUser
) -> PaymentView:
    return payment_view(session, service.create_payment(session, user, data))


@router.post("/finance/payments/{payment_id}/{action}", response_model=PaymentView)
def payment_action(
    payment_id: uuid.UUID,
    action: Literal["confirm", "cancel", "reverse"],
    data: OrderAction,
    session: SessionDep,
    user: CurrentUser,
) -> PaymentView:
    return payment_view(
        session, service.change_payment(session, user, payment_id, action, data)
    )


class FinanceSummary(BaseModel):
    order_amount: Decimal
    pending_amount: Decimal
    confirmed_amount: Decimal
    received_amount: Decimal
    outstanding_amount: Decimal
    expense_amount: Decimal
    paid_expense_amount: Decimal


@router.get("/finance/summary", response_model=FinanceSummary)
def summary(session: SessionDep, user: CurrentUser) -> FinanceSummary:
    with read_context(session):
        require(session, user, "finance.read")
        roots = select(col(FinancialBusiness.id)).where(
            business_filter(session, user), col(FinancialBusiness.status) == "confirmed"
        )
        expense_roots = select(col(Expense.id)).where(
            expense_filter(session, user), col(Expense.status) == "confirmed"
        )
        pending, confirmed = session.exec(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                col(FinancialBusiness.status) == "pending",
                                col(FinancialBusiness.amount),
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                col(FinancialBusiness.status) == "confirmed",
                                col(FinancialBusiness.amount),
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(business_filter(session, user))
        ).one()
        net = case(
            (col(Payment.reversal_of).is_(None), col(Payment.amount)),
            else_=-col(Payment.amount),
        )
        received = session.exec(
            select(func.coalesce(func.sum(net), 0)).where(
                col(Payment.business_id).in_(roots), col(Payment.status) == "confirmed"
            )
        ).one()
        order_amount = session.exec(
            select(func.coalesce(func.sum(col(SalesOrder.total_amount)), 0)).where(
                order_filter(session, user, "finance.read"),
                col(SalesOrder.status) == "confirmed",
            )
        ).one()
        expense_amount = session.exec(
            select(func.coalesce(func.sum(col(Expense.amount)), 0)).where(
                expense_filter(session, user), col(Expense.status) == "confirmed"
            )
        ).one()
        paid_expense = session.exec(
            select(func.coalesce(func.sum(net), 0)).where(
                col(Payment.expense_id).in_(expense_roots),
                col(Payment.status) == "confirmed",
            )
        ).one()
        return FinanceSummary(
            order_amount=order_amount,
            pending_amount=pending,
            confirmed_amount=confirmed,
            received_amount=received,
            outstanding_amount=confirmed - received,
            expense_amount=expense_amount,
            paid_expense_amount=paid_expense,
        )


class NamedOption(BaseModel):
    id: uuid.UUID
    name: str


class FinanceOptions(BaseModel):
    departments: list[NamedOption]
    customers: list[NamedOption]
    orders: list[NamedOption]
    work_orders: list[NamedOption]


@router.get("/finance/options", response_model=FinanceOptions)
def options(session: SessionDep, user: CurrentUser) -> FinanceOptions:
    with read_context(session):
        require(session, user, "expenses.create")
        employee = employee_for(session, user)
        scopes = {
            role.customer_scope
            for role in roles_for(session, user)
            if "expenses.create" in role.permissions
        }
        if not user.is_superuser and not scopes.intersection(
            {"own", "department", "all"}
        ):
            return FinanceOptions(
                departments=[], customers=[], orders=[], work_orders=[]
            )
        all_scope = user.is_superuser or any(
            "expenses.create" in r.permissions and r.customer_scope == "all"
            for r in roles_for(session, user)
        )
        departments = session.exec(
            select(Department).where(
                true()
                if all_scope
                else col(Department.id)
                == (employee.department_id if employee else None)
            )
        ).all()
        customers = session.exec(
            select(Customer)
            .where(customer_filter(session, user, "expenses.create"))
            .limit(100)
        ).all()
        orders = session.exec(
            select(SalesOrder)
            .where(order_filter(session, user, "expenses.create"))
            .order_by(col(SalesOrder.created_at).desc())
            .limit(100)
        ).all()
        source = select(col(SalesOrderLine.id)).where(
            col(SalesOrderLine.order_id).in_([o.id for o in orders])
        )
        works = session.exec(
            select(WorkOrder).where(col(WorkOrder.order_line_id).in_(source)).limit(100)
        ).all()
        if not departments:
            customers, orders, works = [], [], []
        return FinanceOptions(
            departments=[NamedOption(id=d.id, name=d.name) for d in departments],
            customers=[NamedOption(id=c.id, name=c.name) for c in customers],
            orders=[NamedOption(id=o.id, name=o.code) for o in orders],
            work_orders=[NamedOption(id=w.id, name=w.code) for w in works],
        )


def authorize_object(
    session: SessionDep, user: CurrentUser, kind: str, object_id: uuid.UUID
) -> None:
    if kind == "finance_business":
        business_access(session, user, object_id)
    elif kind == "expense":
        expense_access(session, user, object_id)
    else:
        require_payment_read(session, user)
        if not session.exec(
            select(Payment).where(
                col(Payment.id) == object_id, payment_filter(session, user)
            )
        ).first():
            raise HTTPException(404, "收付款不存在或无授权")


@router.get("/finance/audit/{kind}/{object_id}", response_model=list[AuditLog])
def audit(
    kind: Literal["finance_business", "expense", "payment"],
    object_id: uuid.UUID,
    session: SessionDep,
    user: CurrentUser,
) -> list[AuditLog]:
    authorize_object(session, user, kind, object_id)
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_type) == kind, col(AuditLog.object_id) == object_id
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )


class FinanceStatus(BaseModel):
    pending: int
    confirmed: int
    cancelled: int
    note: str = "业务确认不等于正式会计凭证或收入"


@router.get("/sales-orders/{order_id}/finance-status", response_model=FinanceStatus)
def order_finance_status(
    order_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> FinanceStatus:
    accessible_order(session, user, order_id)
    rows = session.exec(
        select(FinancialBusiness).where(col(FinancialBusiness.order_id) == order_id)
    ).all()
    return FinanceStatus(
        pending=sum(b.status == "pending" for b in rows),
        confirmed=sum(b.status == "confirmed" for b in rows),
        cancelled=sum(b.status == "cancelled" for b in rows),
    )


def safe_cell(value: object) -> str:
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


@router.get("/finance/export")
def export_rows(
    session: SessionDep,
    user: CurrentUser,
    kind: Literal["business", "expenses", "payments"] = "business",
    search: str = Query("", max_length=100),
    status: Literal["pending", "confirmed", "cancelled"] | None = None,
) -> Response:
    require(session, user, "finance.export")
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["类型", "编号", "状态", "金额CNY", "说明：业务记录非正式会计凭证"])
    if kind == "business":
        require(session, user, "finance.read")
        rows = session.exec(
            select(FinancialBusiness, Shipment)
            .join(Shipment, col(Shipment.id) == col(FinancialBusiness.shipment_id))
            .join(SalesOrder, col(SalesOrder.id) == col(FinancialBusiness.order_id))
            .where(
                business_filter(session, user),
                business_filter(session, user, "finance.export"),
                col(FinancialBusiness.status) == status if status else true(),
                or_(
                    col(Shipment.code).ilike(
                        "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                    ),
                    col(SalesOrder.code).ilike(
                        "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                    ),
                ),
            )
        ).all()
        for b, s in rows:
            writer.writerow(
                [
                    "发货业务",
                    safe_cell(s.code),
                    b.status,
                    str(b.amount),
                    "测试制度未计税",
                ]
            )
    elif kind == "expenses":
        require(session, user, "expenses.read")
        rows_expense = session.exec(
            select(Expense).where(
                expense_filter(session, user),
                expense_filter(session, user, "finance.export"),
                col(Expense.code).ilike(
                    "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                ),
            )
        ).all()
        for e in rows_expense:
            writer.writerow(
                ["费用", safe_cell(e.code), e.status, str(e.amount), safe_cell(e.notes)]
            )
    else:
        require_payment_read(session, user)
        rows_payment = session.exec(
            select(Payment).where(
                payment_filter(session, user),
                payment_filter(session, user, "finance.export"),
                col(Payment.code).ilike(
                    "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
                ),
            )
        ).all()
        for p in rows_payment:
            writer.writerow(
                [
                    "收款" if p.direction == "receipt" else "付款",
                    safe_cell(p.code),
                    p.status,
                    str(-p.amount if p.reversal_of else p.amount),
                    safe_cell(p.notes),
                ]
            )
    return Response(
        content="\ufeff" + stream.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'},
    )
