from sqlmodel import Session, delete

from app.modules.service_records.models import (
    ServiceProduct,
    ServiceRecord,
    ServiceSupplement,
)
from app.modules.shipping.dispatch_models import InboxNotice
from app.modules.shipping.models import ShippingEvent


def clear_m5(session: Session) -> None:
    from app.modules.feedback.models import BusinessFeedback, FeedbackHistory, ServiceRouting
    from app.modules.sales.models import FulfillmentTask
    from sqlmodel import col
    session.exec(delete(FulfillmentTask).where(col(FulfillmentTask.kind) == "feedback"))
    for model in (
        FeedbackHistory, BusinessFeedback, ServiceRouting,
        InboxNotice,
        ShippingEvent,
        ServiceSupplement,
        ServiceProduct,
        ServiceRecord,
    ):
        session.exec(delete(model))
    session.commit()
