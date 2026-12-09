import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field as InputField
from sqlalchemy import CheckConstraint, Column, DateTime, Numeric, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput

Quantity = Annotated[
    Decimal,
    InputField(
        gt=0,
        le=Decimal("9999999999.9999"),
        max_digits=14,
        decimal_places=4,
        allow_inf_nan=False,
    ),
]


class WarehouseInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    warehouse_type: Literal["raw", "finished", "general"] = "general"
    manager_id: uuid.UUID
    is_active: bool = True
    notes: str = Field(default="", max_length=2000)


class Warehouse(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50)
    name: str = Field(max_length=100)
    warehouse_type: str = Field(max_length=20)
    manager_id: uuid.UUID = Field(foreign_key="employee.id")
    department_id: uuid.UUID = Field(foreign_key="department.id")
    is_active: bool = True
    notes: str = Field(default="", max_length=2000)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class StockLineInput(BusinessInput):
    item_id: uuid.UUID
    quantity: Quantity


class StockInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    warehouse_id: uuid.UUID
    kind: Literal["receipt", "adjust_in", "adjust_out"] = "receipt"
    business_date: date
    source_description: str = Field(min_length=1, max_length=1000)
    lines: list[StockLineInput] = InputField(min_length=1, max_length=100)


class StockCreate(StockInput):
    request_id: uuid.UUID


class StockUpdate(StockInput):
    version: int = Field(ge=1)


class StockDocument(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','confirmed','reversed','cancelled')",
            name="ck_stock_document_status",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    warehouse_id: uuid.UUID = Field(foreign_key="warehouse.id", index=True)
    kind: str = Field(max_length=30)
    business_date: date
    source_description: str = Field(max_length=1000)
    work_order_id: uuid.UUID | None = Field(
        default=None, foreign_key="workorder.id", index=True
    )
    original_issue_id: uuid.UUID | None = Field(
        default=None, foreign_key="stockdocument.id"
    )
    status: str = Field(default="draft", max_length=20)
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    reversal_reason: str = Field(default="", max_length=500)
    version: int = 1


class StockLine(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    document_id: uuid.UUID = Field(foreign_key="stockdocument.id", index=True)
    item_id: uuid.UUID = Field(foreign_key="catalogitem.id")
    item_code: str = Field(max_length=50)
    item_name: str = Field(max_length=200)
    unit_id: uuid.UUID = Field(foreign_key="unitofmeasure.id")
    unit_name: str = Field(max_length=80)
    quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))


class StockBalance(SQLModel, table=True):
    __table_args__ = (CheckConstraint("quantity >= 0", name="ck_stock_nonnegative"),)
    warehouse_id: uuid.UUID = Field(foreign_key="warehouse.id", primary_key=True)
    item_id: uuid.UUID = Field(foreign_key="catalogitem.id", primary_key=True)
    quantity: Decimal = Field(
        default=Decimal("0"), sa_column=Column(Numeric(18, 4), nullable=False)
    )


class StockLedger(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("line_id", "is_reversal", name="uq_stock_line_posting"),
        CheckConstraint(
            "quantity > 0 AND before_quantity >= 0 AND after_quantity >= 0 AND direction IN (-1,1) AND after_quantity = before_quantity + direction * quantity",
            name="ck_stock_ledger_math",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50)
    document_id: uuid.UUID = Field(foreign_key="stockdocument.id", index=True)
    line_id: uuid.UUID = Field(foreign_key="stockline.id")
    warehouse_id: uuid.UUID = Field(foreign_key="warehouse.id", index=True)
    item_id: uuid.UUID = Field(foreign_key="catalogitem.id", index=True)
    business_type: str = Field(max_length=30)
    source_code: str = Field(max_length=50)
    direction: int
    quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    before_quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    after_quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    unit_name: str = Field(max_length=80)
    actor_id: uuid.UUID
    occurred_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    is_reversal: bool = False
    reversal_of: uuid.UUID | None = Field(
        default=None, foreign_key="stockledger.id", unique=True
    )
    notes: str = Field(max_length=1000)
