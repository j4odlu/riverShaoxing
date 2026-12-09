import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column, DateTime
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc


class AuditLog(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    actor_id: uuid.UUID = Field(index=True)
    occurred_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    action: str = Field(max_length=100)
    object_type: str = Field(max_length=50)
    object_id: uuid.UUID = Field(index=True)
    object_code: str = Field(max_length=200)
    changes: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    result: str = Field(default="success", max_length=30)
