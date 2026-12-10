import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field as InputField
from sqlalchemy import CheckConstraint, Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput


class ServiceInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    customer_id: uuid.UUID
    service_date: date
    mode: Literal["onsite", "remote", "other"] = "onsite"
    location: str = Field(default="", max_length=500)
    order_id: uuid.UUID | None = None
    product_ids: list[uuid.UUID] = InputField(default_factory=list, max_length=100)
    purpose: str = Field(min_length=1, max_length=2000)
    content: str = Field(min_length=1, max_length=10000)
    customer_feedback: str = Field(default="", max_length=4000)
    result: str = Field(default="", max_length=4000)
    follow_up: str = Field(default="", max_length=4000)


class ServiceCreate(ServiceInput):
    request_id: uuid.UUID


class ServiceUpdate(ServiceInput):
    version: int = InputField(ge=1)


class SupplementCreate(BusinessInput):
    request_id: uuid.UUID
    reason: str = Field(min_length=1, max_length=500)
    content: str = Field(min_length=1, max_length=6000)


class ServiceRecord(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','submitted','cancelled')",
            name="ck_service_record_status",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    customer_id: uuid.UUID = Field(foreign_key="customer.id", index=True)
    customer_code: str = Field(max_length=50)
    customer_name: str = Field(max_length=200)
    sales_employee_id: uuid.UUID = Field(foreign_key="employee.id")
    technical_employee_id: uuid.UUID = Field(foreign_key="employee.id")
    responsible_technical_id: uuid.UUID = Field(foreign_key="employee.id")
    service_date: date
    mode: str = Field(max_length=20)
    location: str = Field(default="", max_length=500)
    order_id: uuid.UUID | None = Field(default=None, foreign_key="salesorder.id")
    purpose: str = Field(max_length=2000)
    content: str = Field(max_length=10000)
    customer_feedback: str = Field(default="", max_length=4000)
    result: str = Field(default="", max_length=4000)
    follow_up: str = Field(default="", max_length=4000)
    status: str = Field(default="draft", max_length=20)
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    submitted_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )
    version: int = 1


class ServiceProduct(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("service_id", "item_id"),)
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    service_id: uuid.UUID = Field(foreign_key="servicerecord.id", index=True)
    item_id: uuid.UUID = Field(foreign_key="catalogitem.id")
    code: str = Field(max_length=50)
    name: str = Field(max_length=200)
    specification: str = Field(max_length=500)


class ServiceSupplement(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    service_id: uuid.UUID = Field(foreign_key="servicerecord.id", index=True)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    reason: str = Field(max_length=500)
    content: str = Field(max_length=6000)
    author_id: uuid.UUID = Field(foreign_key="employee.id")
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
