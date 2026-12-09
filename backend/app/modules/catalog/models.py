import uuid
from datetime import datetime

from pydantic import Field as InputField
from sqlalchemy import Column, DateTime
from sqlmodel import Field

from app.models import get_datetime_utc
from app.modules.input import BusinessInput


class DictionaryInput(BusinessInput):
    name: str = Field(min_length=1, max_length=80)
    is_active: bool = True


class ItemCategory(DictionaryInput, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(unique=True, max_length=80)


class UnitOfMeasure(DictionaryInput, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(unique=True, max_length=80)


class CatalogInput(BusinessInput):
    code: str = InputField(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=200)
    specification: str = Field(default="", max_length=500)
    category_id: uuid.UUID
    unit_id: uuid.UUID
    is_sellable: bool = False
    is_production: bool = False
    is_stocked: bool = True
    is_active: bool = True
    notes: str = Field(default="", max_length=4000)


class CatalogItem(CatalogInput, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    code: str = Field(unique=True, index=True, max_length=50)
    category_id: uuid.UUID = Field(foreign_key="itemcategory.id")
    unit_id: uuid.UUID = Field(foreign_key="unitofmeasure.id")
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


class CatalogUpdate(CatalogInput):
    version: int = Field(ge=1)
