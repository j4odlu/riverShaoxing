from pathlib import Path

from sqlmodel import Session, delete, select

from app.modules.catalog.models import CatalogItem, ItemCategory, UnitOfMeasure
from app.modules.files.models import BusinessAttachment
from app.modules.sales.models import (
    FulfillmentTask,
    OrderRouting,
    SalesOrder,
    SalesOrderLine,
)


def clear_m2(session: Session) -> None:
    from tests.m3_support import clear_m3
    clear_m3(session)
    for attachment in session.exec(select(BusinessAttachment)).all():
        (
            Path(__file__).resolve().parents[2]
            / ".local/attachments"
            / attachment.id.hex
        ).unlink(missing_ok=True)
    for model in (
        BusinessAttachment,
        FulfillmentTask,
        SalesOrderLine,
        SalesOrder,
        OrderRouting,
        CatalogItem,
        ItemCategory,
        UnitOfMeasure,
    ):
        session.exec(delete(model))
    session.commit()
