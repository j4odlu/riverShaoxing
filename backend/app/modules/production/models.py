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
from app.modules.inventory.models import Quantity, StockLineInput


class WorkOrderInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    order_line_id: uuid.UUID
    quantity: Quantity
    start_date: date
    due_date: date
    owner_id: uuid.UUID
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def dates_valid(self) -> WorkOrderInput:
        if self.due_date < self.start_date:
            raise ValueError("计划完成日期不能早于开始日期")
        return self


class WorkOrderCreate(WorkOrderInput):
    request_id: uuid.UUID


class MaterialCreate(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    request_id: uuid.UUID
    warehouse_id: uuid.UUID
    kind: Literal["material_issue", "material_return"]
    business_date: date
    source_description: str = Field(min_length=1, max_length=1000)
    original_issue_id: uuid.UUID | None = None
    lines: list[StockLineInput] = InputField(min_length=1, max_length=100)

    @model_validator(mode="after")
    def source_valid(self) -> MaterialCreate:
        if (self.kind == "material_return") != (self.original_issue_id is not None):
            raise ValueError("退料必须提供原领料关联，领料不能提供该关联")
        return self


NonnegativeQuantity = Annotated[
    Decimal,
    InputField(
        ge=0,
        le=Decimal("9999999999.9999"),
        max_digits=14,
        decimal_places=4,
        allow_inf_nan=False,
    ),
]


class RecordCreate(BusinessInput):
    request_id: uuid.UUID
    production_date: date
    good_quantity: NonnegativeQuantity
    rejected_quantity: NonnegativeQuantity = Decimal("0")
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def positive_total(self) -> RecordCreate:
        if self.good_quantity + self.rejected_quantity <= 0:
            raise ValueError("本次合格及不合格数量合计必须大于零")
        return self


class FinishedReceiptCreate(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    request_id: uuid.UUID
    warehouse_id: uuid.UUID
    business_date: date
    quantity: Quantity
    source_description: str = Field(min_length=1, max_length=1000)


class ProductionRecord(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "good_quantity >= 0 AND rejected_quantity >= 0 AND good_quantity + rejected_quantity > 0",
            name="ck_production_record_quantities",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    work_order_id: uuid.UUID = Field(foreign_key="workorder.id", index=True)
    production_date: date
    executor_id: uuid.UUID = Field(foreign_key="employee.id")
    good_quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    rejected_quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    cumulative_good: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    notes: str = Field(default="", max_length=2000)
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class WorkOrder(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "planned_quantity > 0 AND completed_quantity >= 0 AND rejected_quantity >= 0 AND received_quantity >= 0 AND received_quantity <= completed_quantity AND completed_quantity + rejected_quantity <= planned_quantity",
            name="ck_work_order_quantities",
        ),
        CheckConstraint(
            "status IN ('draft','released','in_progress','partial','completed','cancelled')",
            name="ck_work_order_status",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    order_line_id: uuid.UUID = Field(foreign_key="salesorderline.id", index=True)
    task_id: uuid.UUID = Field(foreign_key="fulfillmenttask.id")
    item_id: uuid.UUID = Field(foreign_key="catalogitem.id")
    item_code: str = Field(max_length=50)
    item_name: str = Field(max_length=200)
    specification: str = Field(max_length=500)
    unit_id: uuid.UUID = Field(foreign_key="unitofmeasure.id")
    unit_name: str = Field(max_length=80)
    planned_quantity: Decimal = Field(sa_column=Column(Numeric(18, 4), nullable=False))
    completed_quantity: Decimal = Field(
        default=Decimal("0"), sa_column=Column(Numeric(18, 4), nullable=False)
    )
    received_quantity: Decimal = Field(
        default=Decimal("0"), sa_column=Column(Numeric(18, 4), nullable=False)
    )
    rejected_quantity: Decimal = Field(
        default=Decimal("0"), sa_column=Column(Numeric(18, 4), nullable=False)
    )
    department_id: uuid.UUID = Field(foreign_key="department.id", index=True)
    owner_id: uuid.UUID = Field(foreign_key="employee.id")
    start_date: date
    due_date: date
    status: str = Field(default="draft", max_length=20)
    notes: str = Field(default="", max_length=2000)
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    version: int = 1
