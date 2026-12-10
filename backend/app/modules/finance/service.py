import hashlib
import json
import uuid
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.customers.models import Customer
from app.modules.finance.models import (
    Expense,
    ExpenseCreate,
    FinancialAllocation,
    FinancialBusiness,
    Payment,
    PaymentCreate,
)
from app.modules.finance.policy import business_access, expense_access
from app.modules.inventory.models import StockLine
from app.modules.organization.models import Department
from app.modules.organization.policy import (
    customer_filter,
    employee_for,
    require,
    roles_for,
)
from app.modules.organization.service import commit
from app.modules.production.models import WorkOrder
from app.modules.sales.models import OrderAction, SalesOrder, SalesOrderLine
from app.modules.sales.policy import order_filter
from app.modules.shipping.models import Shipment, ShipmentLine


def allocate_shipment(
    session: Session, user: User, shipment: Shipment
) -> FinancialBusiness:
    """Caller holds order lock. Pending business amounts use immutable order snapshots; no accounting entry."""
    existing = session.exec(
        select(FinancialBusiness).where(
            col(FinancialBusiness.shipment_id) == shipment.id
        )
    ).first()
    if existing:
        return existing
    obj = FinancialBusiness(
        shipment_id=shipment.id,
        order_id=shipment.order_id,
        amount=Decimal("0"),
        created_by=user.id,
    )
    session.add(obj)
    session.flush()
    entries = session.exec(
        select(ShipmentLine, StockLine)
        .join(StockLine, col(StockLine.id) == col(ShipmentLine.stock_line_id))
        .where(col(ShipmentLine.shipment_id) == shipment.id)
    ).all()
    total = Decimal("0")
    for line, stock in entries:
        source = session.get(SalesOrderLine, line.order_line_id)
        assert source
        previous = session.exec(
            select(FinancialAllocation, StockLine)
            .join(
                ShipmentLine,
                col(ShipmentLine.id) == col(FinancialAllocation.shipment_line_id),
            )
            .join(StockLine, col(StockLine.id) == col(ShipmentLine.stock_line_id))
            .join(
                FinancialBusiness,
                col(FinancialBusiness.id) == col(FinancialAllocation.business_id),
            )
            .where(
                col(FinancialAllocation.order_line_id) == source.id,
                col(FinancialBusiness.status) != "cancelled",
            )
        ).all()
        prior_quantity = sum((s.quantity for _, s in previous), Decimal("0"))
        prior_amount = sum((a.amount for a, _ in previous), Decimal("0"))
        target = min(
            source.amount,
            ((prior_quantity + stock.quantity) * source.unit_price).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
        )
        amount = target - prior_amount
        if amount < 0:
            raise HTTPException(409, "业务金额尾差不一致，已拒绝提交")
        session.add(
            FinancialAllocation(
                business_id=obj.id,
                shipment_line_id=line.id,
                order_line_id=source.id,
                amount=amount,
            )
        )
        total += amount
    obj.amount = total
    session.add(obj)
    record(
        session,
        user,
        "finance.receive",
        "finance_business",
        obj.id,
        shipment.code,
        {},
        {"amount": str(total), "status": "pending", "policy": obj.policy},
    )
    return obj


def reverse_shipment_finance(
    session: Session, user: User, shipment: Shipment, reason: str
) -> None:
    obj = session.exec(
        select(FinancialBusiness)
        .where(col(FinancialBusiness.shipment_id) == shipment.id)
        .with_for_update()
    ).first()
    if obj:
        if obj.status == "confirmed":
            raise HTTPException(
                409, "财务业务已经确认，不能普通冲销发货；正式退款/财务撤销待确认"
            )
        before = obj.status
        obj.status = "cancelled"
        obj.version += 1
        session.add(obj)
        record(
            session,
            user,
            "finance.source.reverse",
            "finance_business",
            obj.id,
            shipment.code,
            {"status": before},
            {"status": "cancelled", "reason": reason},
        )


def confirmed_paid(
    session: Session,
    business_id: uuid.UUID | None = None,
    expense_id: uuid.UUID | None = None,
) -> Decimal:
    q = select(Payment).where(col(Payment.status) == "confirmed")
    if business_id is not None:
        q = q.where(col(Payment.business_id) == business_id)
    if expense_id is not None:
        q = q.where(col(Payment.expense_id) == expense_id)
    return sum(
        (p.amount * (-1 if p.reversal_of else 1) for p in session.exec(q).all()),
        Decimal("0"),
    )


def confirm_business(
    session: Session, user: User, object_id: uuid.UUID, data: OrderAction
) -> FinancialBusiness:
    original = business_access(session, user, object_id, "finance.confirm")
    session.exec(
        select(SalesOrder)
        .where(col(SalesOrder.id) == original.order_id)
        .with_for_update()
    ).one()
    obj = business_access(session, user, object_id, "finance.confirm", lock=True)
    if obj.status == "confirmed":
        return obj
    if obj.status != "pending" or obj.version != data.version:
        raise HTTPException(409, "业务状态或版本不能确认")
    obj.status = "confirmed"
    obj.confirmed_at = get_datetime_utc()
    obj.confirmed_by = user.id
    obj.version += 1
    session.add(obj)
    record(
        session,
        user,
        "finance.confirm",
        "finance_business",
        obj.id,
        str(obj.id),
        {"status": "pending"},
        {"status": "confirmed", "policy": obj.policy},
    )
    commit(session)
    session.refresh(obj)
    return obj


def create_expense(session: Session, user: User, data: ExpenseCreate) -> Expense:
    require(session, user, "expenses.create")
    employee = employee_for(session, user)
    if not employee:
        raise HTTPException(422, "费用经办必须关联员工")
    scopes = {
        r.customer_scope
        for r in roles_for(session, user)
        if "expenses.create" in r.permissions
    }
    if (
        not user.is_superuser
        and "all" not in scopes
        and not (
            scopes & {"own", "department"}
            and data.department_id == employee.department_id
        )
    ):
        raise HTTPException(403, "费用部门超出录入授权")
    if not session.get(Department, data.department_id):
        raise HTTPException(422, "部门不存在")
    if data.order_id:
        order = session.exec(
            select(SalesOrder).where(
                col(SalesOrder.id) == data.order_id,
                order_filter(session, user, "expenses.create"),
            )
        ).first()
        if not order or (data.customer_id and data.customer_id != order.customer_id):
            raise HTTPException(422, "费用订单不在授权范围或客户不一致")
    if (
        data.customer_id
        and not session.exec(
            select(Customer).where(
                col(Customer.id) == data.customer_id,
                customer_filter(session, user, "expenses.create"),
            )
        ).first()
    ):
        raise HTTPException(404, "关联客户不在费用授权范围")
    if data.work_order_id:
        work = session.get(WorkOrder, data.work_order_id)
        source = session.get(SalesOrderLine, work.order_line_id) if work else None
        if not source or not data.order_id or source.order_id != data.order_id:
            raise HTTPException(422, "生产关联必须同时选择一致的授权来源订单")
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    existing = session.exec(
        select(Expense).where(col(Expense.request_id) == data.request_id)
    ).first()
    if existing:
        if existing.created_by != user.id or existing.request_hash != digest:
            raise HTTPException(409, "费用请求重复且内容不同")
        return expense_access(session, user, existing.id, "expenses.create")
    obj = Expense(
        **data.model_dump(),
        request_hash=digest,
        handler_id=employee.id,
        created_by=user.id,
    )
    obj.code = obj.code.upper()
    session.add(obj)
    record(
        session,
        user,
        "expense.create",
        "expense",
        obj.id,
        obj.code,
        {},
        {
            "amount": str(obj.amount),
            "status": "draft",
            "department_id": str(obj.department_id),
        },
    )
    commit(session)
    session.refresh(obj)
    return obj


def change_expense(
    session: Session, user: User, object_id: uuid.UUID, action: str, data: OrderAction
) -> Expense:
    obj = expense_access(
        session,
        user,
        object_id,
        "expenses.confirm" if action == "confirm" else "expenses.create",
        lock=True,
    )
    target = "confirmed" if action == "confirm" else "cancelled"
    if obj.status == target:
        return obj
    if (
        obj.status != "draft"
        or obj.version != data.version
        or (action == "cancel" and not data.reason)
    ):
        raise HTTPException(409, "仅当前版本费用草稿可以确认或取消")
    obj.status = target
    obj.version += 1
    obj.confirmed_at = get_datetime_utc() if action == "confirm" else None
    session.add(obj)
    record(
        session,
        user,
        f"expense.{action}",
        "expense",
        obj.id,
        obj.code,
        {"status": "draft"},
        {"status": target, "reason": data.reason},
    )
    commit(session)
    session.refresh(obj)
    return obj


def payment_source(
    session: Session,
    user: User,
    business_id: uuid.UUID | None,
    expense_id: uuid.UUID | None,
) -> FinancialBusiness | Expense:
    require(session, user, "finance.payment")
    require(session, user, "finance.read")
    if business_id:
        first = business_access(session, user, business_id, "finance.payment")
        session.exec(
            select(SalesOrder)
            .where(col(SalesOrder.id) == first.order_id)
            .with_for_update()
        ).one()
        return business_access(session, user, business_id, "finance.payment", lock=True)
    assert expense_id
    expense_access(session, user, expense_id, "finance.read")
    return expense_access(session, user, expense_id, "finance.payment", lock=True)


def create_payment(session: Session, user: User, data: PaymentCreate) -> Payment:
    source = payment_source(session, user, data.business_id, data.expense_id)
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    existing = session.exec(
        select(Payment).where(col(Payment.request_id) == data.request_id)
    ).first()
    if existing:
        if existing.request_hash != digest or existing.created_by != user.id:
            raise HTTPException(409, "收付款请求标识内容不同")
        return existing
    if source.status != "confirmed":
        raise HTTPException(409, "只能对已确认业务/费用登记收付款，不开放预收预付")
    if data.amount > source.amount - confirmed_paid(
        session, data.business_id, data.expense_id
    ):
        raise HTTPException(409, "金额超过业务未结清余额，不开放超收超付")
    employee = employee_for(session, user)
    if not employee:
        raise HTTPException(422, "经办必须关联员工")
    obj = Payment(
        **data.model_dump(),
        request_hash=digest,
        handler_id=employee.id,
        created_by=user.id,
    )
    obj.code = obj.code.upper()
    session.add(obj)
    record(
        session,
        user,
        "payment.create",
        "payment",
        obj.id,
        obj.code,
        {},
        {"amount": str(obj.amount), "direction": obj.direction, "status": "draft"},
    )
    commit(session)
    session.refresh(obj)
    return obj


def change_payment(
    session: Session, user: User, object_id: uuid.UUID, action: str, data: OrderAction
) -> Payment:
    require(session, user, "finance.payment")
    initial = session.get(Payment, object_id)
    if not initial:
        raise HTTPException(404, "收付款记录不存在")
    source = payment_source(session, user, initial.business_id, initial.expense_id)
    obj = session.exec(
        select(Payment)
        .where(col(Payment.id) == object_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if action == "reverse":
        existing = session.exec(
            select(Payment).where(col(Payment.reversal_of) == obj.id)
        ).first()
        if existing:
            return existing
        if obj.status != "confirmed" or obj.reversal_of or not data.reason.strip():
            raise HTTPException(409, "仅有效确认记录可按原因追加冲销")
        employee = employee_for(session, user)
        if not employee:
            raise HTTPException(422, "冲销经办必须关联在职员工")
        reverse = Payment(
            **obj.model_dump(
                exclude={
                    "id",
                    "code",
                    "request_id",
                    "request_hash",
                    "created_at",
                    "created_by",
                    "confirmed_at",
                    "handler_id",
                    "version",
                    "reversal_of",
                }
            ),
            code=f"REV-{uuid.uuid4().hex}",
            request_id=uuid.uuid4(),
            request_hash="reversal",
            reversal_of=obj.id,
            created_by=user.id,
            handler_id=employee.id,
            confirmed_at=get_datetime_utc(),
        )
        reverse.notes = data.reason
        session.add(reverse)
        record(
            session,
            user,
            "payment.reverse",
            "payment",
            reverse.id,
            reverse.code,
            {},
            {
                "amount": str(obj.amount),
                "reversal_of": str(obj.id),
                "reason": data.reason,
            },
        )
        commit(session)
        session.refresh(reverse)
        return reverse
    target = "confirmed" if action == "confirm" else "cancelled"
    if obj.status == target:
        return obj
    if (
        obj.status != "draft"
        or obj.version != data.version
        or (action == "cancel" and not data.reason)
    ):
        raise HTTPException(409, "收付款状态或版本不允许操作")
    if action == "confirm" and (
        source.status != "confirmed"
        or obj.amount
        > source.amount - confirmed_paid(session, obj.business_id, obj.expense_id)
    ):
        raise HTTPException(409, "来源未确认或超过当前剩余余额")
    obj.status = target
    obj.version += 1
    obj.confirmed_at = get_datetime_utc() if action == "confirm" else None
    session.add(obj)
    record(
        session,
        user,
        f"payment.{action}",
        "payment",
        obj.id,
        obj.code,
        {"status": "draft"},
        {"status": target, "reason": data.reason},
    )
    commit(session)
    session.refresh(obj)
    return obj
