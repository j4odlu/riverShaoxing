import uuid
from typing import Literal

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from app.modules.input import BusinessInput

Permission = Literal[
    "people.read",
    "people.manage",
    "matters.read",
    "matters.create",
    "matters.update",
    "matters.submit",
    "matters.receive",
    "matters.assign",
    "matters.work",
    "lab.read",
    "lab.create",
    "lab.update",
    "lab.submit",
    "lab.cancel",
    "lab.receive",
    "lab.assign",
    "lab.work",
    "lab.report",
    "lab.confirm",
    "lab.publish",
    "feedback.read",
    "feedback.create",
    "feedback.update",
    "feedback.submit",
    "feedback.receive",
    "feedback.assign",
    "feedback.work",
    "feedback.close",
    "services.read",
    "services.create",
    "services.update",
    "services.submit",
    "services.supplement",
    "customers.read",
    "customers.create",
    "customers.update",
    "customers.assign",
    "organization.manage",
    "audit.read",
    "catalog.read",
    "catalog.manage",
    "orders.read",
    "orders.create",
    "orders.update",
    "orders.confirm",
    "orders.cancel",
    "orders.price",
    "tasks.read",
    "tasks.receive",
    "finance.read",
    "finance.confirm",
    "finance.payment",
    "finance.export",
    "expenses.read",
    "expenses.create",
    "expenses.confirm",
    "dispatch.read",
    "dispatch.ready",
    "logistics.manage",
    "shipments.read",
    "shipments.create",
    "shipments.confirm",
    "shipments.reverse",
    "inventory.read",
    "inventory.manage",
    "inventory.receipt",
    "inventory.issue",
    "inventory.adjust",
    "inventory.reverse",
    "production.read",
    "production.manage",
    "production.record",
]
Scope = Literal["own", "department", "granted", "all"]


class DepartmentInput(BusinessInput):
    name: str = Field(min_length=1, max_length=100)
    parent_id: uuid.UUID | None = None


class Department(DepartmentInput, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(min_length=1, max_length=100, unique=True)
    parent_id: uuid.UUID | None = Field(default=None, foreign_key="department.id")


class PositionInput(BusinessInput):
    name: str = Field(min_length=1, max_length=100)


class Position(PositionInput, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(min_length=1, max_length=100, unique=True)


class RoleInput(BusinessInput):
    name: str = Field(min_length=1, max_length=100)
    permissions: list[Permission] = []
    customer_scope: Scope = "own"


class Role(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(unique=True, max_length=100)
    permissions: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    customer_scope: str = Field(default="own", max_length=20)


class EmployeeInput(BusinessInput):
    name: str = Field(min_length=1, max_length=100)
    department_id: uuid.UUID
    position_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    is_active: bool = True
    role_ids: list[uuid.UUID] = []


class Employee(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(max_length=100)
    department_id: uuid.UUID = Field(foreign_key="department.id", index=True)
    position_id: uuid.UUID | None = Field(default=None, foreign_key="position.id")
    user_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", unique=True, ondelete="SET NULL"
    )
    is_active: bool = True


class EmployeeRole(SQLModel, table=True):
    employee_id: uuid.UUID = Field(foreign_key="employee.id", primary_key=True)
    role_id: uuid.UUID = Field(foreign_key="role.id", primary_key=True)
