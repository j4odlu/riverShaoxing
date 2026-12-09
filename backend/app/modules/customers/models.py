import uuid
from datetime import datetime

from pydantic import Field as InputField
from sqlalchemy import CheckConstraint, Column, DateTime
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput


class CustomerInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="普通客户", min_length=1, max_length=100)
    contact_name: str = Field(default="", max_length=100)
    phone: str = Field(default="", max_length=50)
    address: str = Field(default="", max_length=500)
    sales_employee_id: uuid.UUID
    technical_employee_id: uuid.UUID
    is_active: bool = True
    notes: str = Field(default="", max_length=4000)


class Customer(CustomerInput, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, index=True, max_length=50)
    sales_employee_id: uuid.UUID = Field(foreign_key="employee.id", index=True)
    technical_employee_id: uuid.UUID = Field(foreign_key="employee.id", index=True)
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    version: int = 1


class CustomerUpdate(CustomerInput):
    version: int = Field(ge=1)


class CustomerAssignment(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    customer_id: uuid.UUID = Field(foreign_key="customer.id", index=True)
    sales_employee_id: uuid.UUID = Field(foreign_key="employee.id")
    technical_employee_id: uuid.UUID = Field(foreign_key="employee.id")
    changed_by: uuid.UUID
    started_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    ended_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class CustomerGrant(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "access IN ('read', 'update')", name="ck_customer_grant_access"
        ),
    )
    customer_id: uuid.UUID = Field(foreign_key="customer.id", primary_key=True)
    employee_id: uuid.UUID = Field(foreign_key="employee.id", primary_key=True)
    access: str = Field(default="read", max_length=20)
