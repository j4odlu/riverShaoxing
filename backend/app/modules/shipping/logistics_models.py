import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, model_validator
from pydantic import Field as InputField
from sqlalchemy import Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models import get_datetime_utc
from app.modules.input import BusinessInput


class TrackingInput(BusinessInput):
    carrier: str = Field(min_length=1, max_length=100)
    tracking_number: str = Field(min_length=1, max_length=100)
    contact: str = Field(default="", max_length=200)
    status: Literal[
        "registered", "in_transit", "delivered", "exception", "cancelled"
    ] = "registered"
    shipping_at: AwareDatetime | None = None
    expected_at: AwareDatetime | None = None
    signed_at: AwareDatetime | None = None
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def dates_valid(self) -> TrackingInput:
        if self.status in ("in_transit", "delivered") and self.shipping_at is None:
            raise ValueError("在途或签收必须填写实际交物流时间")
        if self.status == "delivered" and self.signed_at is None:
            raise ValueError("已签收必须填写签收时间")
        if self.signed_at and (
            not self.shipping_at or self.signed_at < self.shipping_at
        ):
            raise ValueError("签收不能早于实际发货")
        if (
            self.expected_at
            and self.shipping_at
            and self.expected_at < self.shipping_at
        ):
            raise ValueError("预计到达不能早于实际发货")
        return self


class TrackingCreate(TrackingInput):
    request_id: uuid.UUID


class TrackingUpdate(TrackingInput):
    version: int = InputField(ge=1)
    reason: str = Field(min_length=1, max_length=500)


class Tracking(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("shipment_id", "carrier", "tracking_number"),)
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    shipment_id: uuid.UUID = Field(foreign_key="shipment.id", index=True)
    request_id: uuid.UUID = Field(unique=True)
    request_hash: str = Field(max_length=64)
    carrier: str = Field(max_length=100)
    tracking_number: str = Field(max_length=100)
    contact: str = Field(default="", max_length=200)
    status: str = Field(default="registered", max_length=20)
    shipping_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )
    expected_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )
    signed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )
    handoff_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )
    notes: str = Field(default="", max_length=2000)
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
