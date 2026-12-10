import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field as InputField
from sqlalchemy import JSON, CheckConstraint, Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput


class RoutingInput(BusinessInput):
    lab_department_id: uuid.UUID | None = None
    office_department_id: uuid.UUID


class ServiceRouting(SQLModel, table=True):
    id: int = Field(default=1, primary_key=True)
    office_department_id: uuid.UUID = Field(foreign_key="department.id")
    lab_department_id: uuid.UUID | None = Field(
        default=None, foreign_key="department.id"
    )


class FeedbackInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    customer_id: uuid.UUID
    category: Literal["quality", "usage", "need", "improvement", "other"]
    title: str = InputField(min_length=1, max_length=200)
    description: str = InputField(min_length=1, max_length=8000)
    urgency: Literal["normal", "urgent"] = "normal"
    product_ids: list[uuid.UUID] = InputField(default_factory=list, max_length=100)
    order_id: uuid.UUID | None = None
    service_id: uuid.UUID | None = None


class FeedbackCreate(FeedbackInput):
    request_id: uuid.UUID


class FeedbackUpdate(FeedbackInput):
    version: int = Field(ge=1)


class BusinessFeedback(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','submitted','received','assigned','processing','resolved','closed','cancelled')",
            name="ck_feedback_state",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, max_length=50, index=True)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    customer_id: uuid.UUID = Field(foreign_key="customer.id", index=True)
    customer_code: str = Field(max_length=50)
    customer_name: str = Field(max_length=200)
    creator_id: uuid.UUID = Field(foreign_key="employee.id")
    created_by: uuid.UUID
    category: str = Field(max_length=30)
    title: str = Field(max_length=200)
    description: str = Field(max_length=8000)
    urgency: str = Field(default="normal", max_length=20)
    products: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    order_id: uuid.UUID | None = Field(default=None, foreign_key="salesorder.id")
    service_id: uuid.UUID | None = Field(default=None, foreign_key="servicerecord.id")
    office_department_id: uuid.UUID | None = Field(
        default=None, foreign_key="department.id"
    )
    department_id: uuid.UUID | None = Field(default=None, foreign_key="department.id")
    assignee_id: uuid.UUID | None = Field(default=None, foreign_key="employee.id")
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


class FeedbackAction(BusinessInput):
    version: int = Field(ge=1)
    reason: str = InputField(default="", max_length=1000)
    department_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    content: str = InputField(default="", max_length=8000)


class FeedbackHistory(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("feedback_id", "sequence"),)
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    feedback_id: uuid.UUID = Field(foreign_key="businessfeedback.id", index=True)
    sequence: int
    action: str = Field(max_length=30)
    from_status: str = Field(max_length=20)
    to_status: str = Field(max_length=20)
    actor_id: uuid.UUID = Field(foreign_key="employee.id")
    department_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    reason: str = Field(default="", max_length=1000)
    content: str = Field(default="", max_length=8000)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
