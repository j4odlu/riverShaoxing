import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field as InputField
from sqlalchemy import JSON, CheckConstraint, Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput


class LabInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    customer_id: uuid.UUID
    product_ids: list[uuid.UUID] = InputField(default_factory=list, max_length=100)
    name: str = InputField(min_length=1, max_length=200)
    purpose: str = InputField(min_length=1, max_length=4000)
    requirements: str = InputField(min_length=1, max_length=8000)
    sample_description: str = InputField(min_length=1, max_length=4000)
    desired_date: date
    service_id: uuid.UUID | None = None
    feedback_id: uuid.UUID | None = None


class LabCreate(LabInput):
    request_id: uuid.UUID


class LabUpdate(LabInput):
    version: int = Field(ge=1)


class LabRequest(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','submitted','returned','received','assigned','processing','execution_completed','report_published','cancelled')",
            name="ck_lab_request_state",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(max_length=50, unique=True, index=True)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    customer_id: uuid.UUID = Field(foreign_key="customer.id", index=True)
    customer_code: str = Field(max_length=50)
    customer_name: str = Field(max_length=200)
    applicant_id: uuid.UUID = Field(foreign_key="employee.id")
    sales_employee_id: uuid.UUID = Field(foreign_key="employee.id")
    technical_employee_id: uuid.UUID = Field(foreign_key="employee.id")
    created_by: uuid.UUID
    name: str = Field(max_length=200)
    purpose: str = Field(max_length=4000)
    requirements: str = Field(max_length=8000)
    sample_description: str = Field(max_length=4000)
    desired_date: date
    products: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    service_id: uuid.UUID | None = Field(default=None, foreign_key="servicerecord.id")
    feedback_id: uuid.UUID | None = Field(
        default=None, foreign_key="businessfeedback.id"
    )
    lab_department_id: uuid.UUID | None = Field(
        default=None, foreign_key="department.id"
    )
    assignee_id: uuid.UUID | None = Field(default=None, foreign_key="employee.id")
    planned_date: date | None = None
    status: str = Field(default="draft", max_length=30, index=True)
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
    execution_completed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class LabAction(BusinessInput):
    version: int = Field(ge=1)
    reason: str = InputField(default="", max_length=1000)
    assignee_id: uuid.UUID | None = None
    planned_date: date | None = None


class LabHistory(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("lab_id", "sequence"),)
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    lab_id: uuid.UUID = Field(foreign_key="labrequest.id", index=True)
    sequence: int
    action: str = Field(max_length=30)
    from_status: str = Field(max_length=30)
    to_status: str = Field(max_length=30)
    actor_id: uuid.UUID = Field(foreign_key="employee.id")
    assignee_id: uuid.UUID | None = None
    reason: str = Field(default="", max_length=1000)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class ExecutionInput(BusinessInput):
    request_id: uuid.UUID
    execution_date: date
    content: str = InputField(min_length=1, max_length=8000)
    method: str = InputField(min_length=1, max_length=4000)
    process: str = InputField(min_length=1, max_length=8000)
    data_text: str = InputField(min_length=1, max_length=8000)
    result: str = InputField(min_length=1, max_length=8000)
    conclusion: str = InputField(min_length=1, max_length=8000)
    outcome: Literal["success", "failed"] = "success"
    remarks: str = InputField(default="", max_length=4000)


class LabExecution(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    lab_id: uuid.UUID = Field(foreign_key="labrequest.id", index=True)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    executor_id: uuid.UUID = Field(foreign_key="employee.id")
    created_by: uuid.UUID
    execution_date: date
    content: str = Field(max_length=8000)
    method: str = Field(max_length=4000)
    process: str = Field(max_length=8000)
    data_text: str = Field(max_length=8000)
    result: str = Field(max_length=8000)
    conclusion: str = Field(max_length=8000)
    outcome: str = Field(max_length=20)
    remarks: str = Field(default="", max_length=4000)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class ReportInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = InputField(min_length=1, max_length=200)
    report_date: date
    summary: str = InputField(min_length=1, max_length=8000)


class ReportCreate(ReportInput):
    request_id: uuid.UUID
    previous_report_id: uuid.UUID | None = None
    correction_reason: str = InputField(default="", max_length=1000)


class ReportUpdate(ReportInput):
    revision: int = Field(ge=1)


class ReportAction(BusinessInput):
    revision: int = Field(ge=1)
    reason: str = InputField(default="", max_length=1000)


class LabReport(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("lab_id", "version", name="uq_lab_report_version"),
        UniqueConstraint("code", "version", name="uq_lab_report_code_version"),
        CheckConstraint(
            "status IN ('draft','confirmed','published')", name="ck_lab_report_state"
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    lab_id: uuid.UUID = Field(foreign_key="labrequest.id", index=True)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    code: str = Field(max_length=50, index=True)
    name: str = Field(max_length=200)
    version: int
    revision: int = 1
    report_date: date
    summary: str = Field(max_length=8000)
    compiler_id: uuid.UUID = Field(foreign_key="employee.id")
    created_by: uuid.UUID
    previous_report_id: uuid.UUID | None = Field(
        default=None, foreign_key="labreport.id"
    )
    correction_reason: str = Field(default="", max_length=1000)
    status: str = Field(default="draft", max_length=20, index=True)
    confirmed_by: uuid.UUID | None = None
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    published_by: uuid.UUID | None = None
    published_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
