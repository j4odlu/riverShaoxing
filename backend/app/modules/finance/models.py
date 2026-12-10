import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field as InputField
from pydantic import model_validator
from sqlalchemy import CheckConstraint, Column, DateTime, Numeric
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput

Money = Annotated[
    Decimal,
    InputField(
        gt=0,
        le=Decimal("9999999999999999.99"),
        max_digits=18,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]


class FinancialBusiness(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "amount >= 0 AND status IN ('pending','confirmed','cancelled')",
            name="ck_finance_business_amount_status",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    shipment_id: uuid.UUID = Field(foreign_key="shipment.id", unique=True)
    order_id: uuid.UUID = Field(foreign_key="salesorder.id", index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(18, 2), nullable=False))
    currency: str = Field(default="CNY", max_length=3)
    policy: str = Field(default="M4_TEST_BUSINESS_NOT_ACCOUNTING_NO_TAX", max_length=80)
    status: str = Field(default="pending", max_length=20)
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    confirmed_by: uuid.UUID | None = None
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )
    version: int = 1


class FinancialAllocation(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_financial_allocation_amount"),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    business_id: uuid.UUID = Field(foreign_key="financialbusiness.id", index=True)
    shipment_line_id: uuid.UUID = Field(foreign_key="shipmentline.id", unique=True)
    order_line_id: uuid.UUID = Field(foreign_key="salesorderline.id")
    amount: Decimal = Field(sa_column=Column(Numeric(18, 2), nullable=False))


class ExpenseCreate(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    request_id: uuid.UUID
    category: str = Field(min_length=1, max_length=100)
    occurred_on: date
    amount: Money
    currency: Literal["CNY"] = "CNY"
    department_id: uuid.UUID
    counterparty: str = Field(default="", max_length=200)
    notes: str = Field(min_length=1, max_length=2000)
    customer_id: uuid.UUID | None = None
    order_id: uuid.UUID | None = None
    work_order_id: uuid.UUID | None = None


class Expense(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "amount > 0 AND currency = 'CNY' AND status IN ('draft','confirmed','cancelled')",
            name="ck_expense_amount_status",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    category: str = Field(max_length=100)
    occurred_on: date
    amount: Decimal = Field(sa_column=Column(Numeric(18, 2), nullable=False))
    currency: str = Field(default="CNY", max_length=3)
    department_id: uuid.UUID = Field(foreign_key="department.id", index=True)
    handler_id: uuid.UUID = Field(foreign_key="employee.id")
    counterparty: str = Field(default="", max_length=200)
    notes: str = Field(max_length=2000)
    customer_id: uuid.UUID | None = Field(default=None, foreign_key="customer.id")
    order_id: uuid.UUID | None = Field(default=None, foreign_key="salesorder.id")
    work_order_id: uuid.UUID | None = Field(default=None, foreign_key="workorder.id")
    status: str = Field(default="draft", max_length=20)
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )
    version: int = 1


class PaymentCreate(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    request_id: uuid.UUID
    business_id: uuid.UUID | None = None
    expense_id: uuid.UUID | None = None
    direction: Literal["receipt", "payment"]
    amount: Money
    currency: Literal["CNY"] = "CNY"
    paid_on: date
    method: str = Field(min_length=1, max_length=100)
    counterparty: str = Field(min_length=1, max_length=200)
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def source_valid(self) -> PaymentCreate:
        if (
            self.direction == "receipt" and (not self.business_id or self.expense_id)
        ) or (
            self.direction == "payment" and (not self.expense_id or self.business_id)
        ):
            raise ValueError("收款仅关联已确认业务，付款仅关联已确认费用")
        return self


class Payment(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "amount > 0 AND currency = 'CNY' AND status IN ('draft','confirmed','cancelled') AND ((direction='receipt' AND business_id IS NOT NULL AND expense_id IS NULL) OR (direction='payment' AND expense_id IS NOT NULL AND business_id IS NULL))",
            name="ck_payment_source_amount",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    business_id: uuid.UUID | None = Field(
        default=None, foreign_key="financialbusiness.id", index=True
    )
    expense_id: uuid.UUID | None = Field(
        default=None, foreign_key="expense.id", index=True
    )
    direction: str = Field(max_length=10)
    amount: Decimal = Field(sa_column=Column(Numeric(18, 2), nullable=False))
    currency: str = Field(default="CNY", max_length=3)
    paid_on: date
    method: str = Field(max_length=100)
    counterparty: str = Field(max_length=200)
    notes: str = Field(default="", max_length=2000)
    status: str = Field(default="draft", max_length=20)
    handler_id: uuid.UUID = Field(foreign_key="employee.id")
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )
    reversal_of: uuid.UUID | None = Field(
        default=None, foreign_key="payment.id", unique=True
    )
    version: int = 1
