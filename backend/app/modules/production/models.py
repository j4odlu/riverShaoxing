import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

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


class WorkOrder(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "planned_quantity > 0 AND completed_quantity >= 0 AND received_quantity >= 0 AND received_quantity <= completed_quantity AND completed_quantity <= planned_quantity",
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
