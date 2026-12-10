import uuid
from datetime import date, datetime

from pydantic import Field as InputField
from sqlalchemy import CheckConstraint, Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput
from app.modules.inventory.models import Quantity


class ShipmentLineInput(BusinessInput):
    order_line_id: uuid.UUID
    quantity: Quantity


class ShipmentCreate(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    request_id: uuid.UUID
    order_id: uuid.UUID
    warehouse_id: uuid.UUID
    shipping_date: date
    notes: str = Field(default="", max_length=2000)
    lines: list[ShipmentLineInput] = InputField(min_length=1, max_length=100)


class Shipment(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    order_id: uuid.UUID = Field(foreign_key="salesorder.id", index=True)
    stock_document_id: uuid.UUID = Field(foreign_key="stockdocument.id", unique=True)
    task_id: uuid.UUID = Field(foreign_key="fulfillmenttask.id")
    department_id: uuid.UUID = Field(foreign_key="department.id", index=True)
    customer_code: str = Field(max_length=50)
    customer_name: str = Field(max_length=200)
    sales_employee_id: uuid.UUID = Field(foreign_key="employee.id")
    recipient: str = Field(max_length=100)
    recipient_phone: str = Field(max_length=50)
    delivery_address: str = Field(max_length=500)
    notes: str = Field(default="", max_length=2000)


class ShipmentLine(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("shipment_id", "order_line_id"),)
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    shipment_id: uuid.UUID = Field(foreign_key="shipment.id", index=True)
    order_line_id: uuid.UUID = Field(foreign_key="salesorderline.id")
    stock_line_id: uuid.UUID = Field(foreign_key="stockline.id", unique=True)
    specification: str = Field(max_length=500)


class ShippingEvent(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("shipment_id", "kind"),
        UniqueConstraint(
            "source_type", "source_id", "kind", name="uq_event_business_source"
        ),
        CheckConstraint(
            "state IN ('pending','processed','failed')", name="ck_shipping_event_state"
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    shipment_id: uuid.UUID | None = Field(
        default=None, foreign_key="shipment.id", index=True
    )
    source_type: str = Field(default="shipment", max_length=30)
    source_id: uuid.UUID | None = None
    kind: str = Field(max_length=100)
    state: str = Field(default="pending", max_length=20)
    attempts: int = 0
    error: str = Field(default="", max_length=500)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    processed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
