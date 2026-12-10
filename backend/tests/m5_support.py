from sqlmodel import Session, delete

from app.modules.service_records.models import (
    ServiceProduct,
    ServiceRecord,
    ServiceSupplement,
)
from app.modules.shipping.dispatch_models import InboxNotice
from app.modules.shipping.models import ShippingEvent


def clear_m5(session: Session) -> None:
    for model in (
        InboxNotice,
        ShippingEvent,
        ServiceSupplement,
        ServiceProduct,
        ServiceRecord,
    ):
        session.exec(delete(model))
    session.commit()
