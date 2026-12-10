import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field as InputField
from pydantic import model_validator
from sqlalchemy import CheckConstraint, Column, DateTime, Numeric, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput


class OrderLineInput(BusinessInput):
    item_id: uuid.UUID
    quantity: Decimal = InputField(
        gt=0,
        le=Decimal("9999999999.9999"),
        max_digits=14,
        decimal_places=4,
        allow_inf_nan=False,
    )
    unit_price: Decimal = InputField(
        ge=0,
        le=Decimal("9999999999.9999"),
        max_digits=14,
        decimal_places=4,
        allow_inf_nan=False,
    )


class OrderInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    customer_id: uuid.UUID
    order_date: date
    delivery_date: date
    recipient: str = Field(min_length=1, max_length=100)
    recipient_phone: str = Field(min_length=1, max_length=50)
    delivery_address: str = Field(min_length=1, max_length=500)
    notes: str = Field(default="", max_length=4000)
    lines: list[OrderLineInput] = InputField(min_length=1, max_length=100)

    @model_validator(mode="after")
    def delivery_not_before_order(self) -> OrderInput:
        if self.delivery_date < self.order_date:
            raise ValueError("计划交付日期不能早于下单日期")
        return self


class OrderCreate(OrderInput):
    request_id: uuid.UUID


class OrderUpdate(OrderInput):
    version: int = Field(ge=1)


class OrderAction(BusinessInput):
    version: int = Field(ge=1)
    reason: str = Field(default="", max_length=500)


class SalesOrder(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','confirmed','cancelled')", name="ck_sales_order_status"
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, index=True, max_length=50)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    customer_id: uuid.UUID = Field(foreign_key="customer.id", index=True)
    customer_code: str = Field(max_length=50)
    customer_name: str = Field(max_length=200)
    sales_employee_id: uuid.UUID = Field(foreign_key="employee.id")
    order_date: date
    delivery_date: date
    recipient: str = Field(max_length=100)
    recipient_phone: str = Field(max_length=50)
    delivery_address: str = Field(max_length=500)
    notes: str = Field(default="", max_length=4000)
    status: str = Field(default="draft", max_length=20, index=True)
    total_amount: Decimal = Field(sa_column=Column(Numeric(18, 2), nullable=False))
    pricing_policy: str = Field(default="M2_TEST_NET_CNY_NO_TAX", max_length=50)
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    cancelled_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    cancel_reason: str = Field(default="", max_length=500)
    version: int = 1


class SalesOrderLine(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("order_id", "line_number"),
        CheckConstraint(
            "quantity > 0 AND unit_price >= 0 AND amount >= 0",
            name="ck_order_line_numbers",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    order_id: uuid.UUID = Field(foreign_key="salesorder.id", index=True)
    line_number: int
    item_id: uuid.UUID = Field(foreign_key="catalogitem.id")
    item_code: str = Field(max_length=50)
    item_name: str = Field(max_length=200)
    specification: str = Field(max_length=500)
    unit_name: str = Field(max_length=80)
    quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    unit_price: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    amount: Decimal = Field(sa_column=Column(Numeric(18, 2), nullable=False))


class RoutingInput(BusinessInput):
    production_department_id: uuid.UUID
    warehouse_department_id: uuid.UUID


class OrderRouting(RoutingInput, table=True):
    id: int = Field(default=1, primary_key=True)
    production_department_id: uuid.UUID = Field(foreign_key="department.id")
    warehouse_department_id: uuid.UUID = Field(foreign_key="department.id")


class FulfillmentTask(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("order_id", "kind", name="uq_order_task_kind"),
        UniqueConstraint("kind", "source_id", name="uq_task_business_source"),
        CheckConstraint(
            "(kind IN ('production','warehouse') AND order_id IS NOT NULL AND source_id IS NULL AND status IN ('pending','received','cancelled')) OR (kind IN ('feedback','laboratory') AND order_id IS NULL AND source_id IS NOT NULL AND customer_id IS NOT NULL AND status IN ('pending','received','processing','resolved','awaiting_report','returned','completed','cancelled')) OR (kind = 'matter' AND order_id IS NULL AND customer_id IS NULL AND source_id IS NOT NULL AND status IN ('pending','received','processing','completed','cancelled'))",
            name="ck_fulfillment_task_state",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    order_id: uuid.UUID | None = Field(
        default=None, foreign_key="salesorder.id", index=True
    )
    source_id: uuid.UUID | None = Field(default=None, index=True)
    customer_id: uuid.UUID | None = Field(default=None, foreign_key="customer.id")
    assignee_id: uuid.UUID | None = Field(default=None, foreign_key="employee.id")
    department_id: uuid.UUID = Field(foreign_key="department.id", index=True)
    kind: str = Field(max_length=20)
    status: str = Field(default="pending", max_length=20)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    received_by: uuid.UUID | None = None
    received_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


TaskKind = Literal["production", "warehouse"]
