import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc


class BusinessAttachment(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    object_type: str = Field(max_length=30, index=True)
    object_id: uuid.UUID = Field(index=True)
    sha256: str | None = Field(default=None, max_length=64)
    filename: str = Field(max_length=255)
    size: int
    created_by: uuid.UUID
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
