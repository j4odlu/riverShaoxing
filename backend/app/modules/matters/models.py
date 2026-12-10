import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field as InputField
from sqlalchemy import CheckConstraint, Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput

MatterKind = Literal["administrative", "publicity", "supervision"]


class MatterInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    kind: MatterKind = "administrative"
    title: str = InputField(min_length=1, max_length=200)
    description: str = InputField(min_length=1, max_length=8000)
    requested_date: date | None = None


class MatterCreate(MatterInput):
    request_id: uuid.UUID


class MatterUpdate(MatterInput):
    version: int = Field(ge=1)


class MatterRoutingInput(BusinessInput):
    kind: MatterKind
    department_id: uuid.UUID


class MatterRouting(SQLModel, table=True):
    kind: str = Field(primary_key=True, max_length=30)
    department_id: uuid.UUID = Field(foreign_key="department.id")


class DepartmentMatter(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','submitted','received','processing','completed','cancelled')",
            name="ck_matter_status",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50, index=True)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    kind: str = Field(max_length=30, index=True)
    title: str = Field(max_length=200)
    description: str = Field(max_length=8000)
    requested_date: date | None = None
    creator_id: uuid.UUID = Field(foreign_key="employee.id", index=True)
    creator_department_id: uuid.UUID = Field(foreign_key="department.id")
    created_by: uuid.UUID
    department_id: uuid.UUID | None = Field(
        default=None, foreign_key="department.id", index=True
    )
    assignee_id: uuid.UUID | None = Field(
        default=None, foreign_key="employee.id", index=True
    )
    status: str = Field(default="draft", max_length=20, index=True)
    result: str = Field(default="", max_length=8000)
    version: int = 1
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    submitted_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    completed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class MatterAction(BusinessInput):
    version: int = Field(ge=1)
    reason: str = InputField(default="", max_length=1000)
    content: str = InputField(default="", max_length=8000)
    assignee_id: uuid.UUID | None = None


class MatterHistory(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("matter_id", "sequence"),)
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    matter_id: uuid.UUID = Field(foreign_key="departmentmatter.id", index=True)
    sequence: int
    action: str = Field(max_length=30)
    from_status: str = Field(max_length=20)
    to_status: str = Field(max_length=20)
    actor_id: uuid.UUID = Field(foreign_key="employee.id")
    assignee_id: uuid.UUID | None = None
    reason: str = Field(default="", max_length=1000)
    content: str = Field(default="", max_length=8000)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
