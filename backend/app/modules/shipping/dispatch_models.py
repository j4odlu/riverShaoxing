import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Column, DateTime
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput


class ReadyInput(BusinessInput):
    order_id: uuid.UUID
    warehouse_id: uuid.UUID


class DispatchDeadline(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "state IN ('active','completed','cancelled')",
            name="ck_dispatch_deadline_state",
        ),
        CheckConstraint(
            "reminder_state IN ('pending','sent','failed')",
            name="ck_dispatch_reminder_state",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    task_id: uuid.UUID = Field(foreign_key="fulfillmenttask.id", unique=True)
    order_id: uuid.UUID = Field(foreign_key="salesorder.id", index=True)
    warehouse_id: uuid.UUID = Field(foreign_key="warehouse.id")
    ready_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    due_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True)
    )
    state: str = Field(default="active", max_length=20)
    reminder_state: str = Field(default="pending", max_length=20)
    attempts: int = 0
    error: str = Field(default="", max_length=500)
    created_by: uuid.UUID


class InboxNotice(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    dedupe_key: str = Field(unique=True, max_length=200)
    recipient_id: uuid.UUID = Field(foreign_key="employee.id", index=True)
    source_type: str = Field(max_length=30)
    source_id: uuid.UUID
    order_id: uuid.UUID | None = Field(
        default=None, foreign_key="salesorder.id", index=True
    )
    kind: str = Field(max_length=100)
    is_read: bool = False
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
