from sqlmodel import Session, delete

from app.modules.service_records.models import (
    ServiceProduct,
    ServiceRecord,
    ServiceSupplement,
)
from app.modules.shipping.dispatch_models import InboxNotice
from app.modules.shipping.models import ShippingEvent


def clear_m5(session: Session) -> None:
    from sqlmodel import col

    from app.modules.feedback.models import (
        BusinessFeedback,
        FeedbackHistory,
        ServiceRouting,
    )
    from app.modules.laboratory.models import (
        LabExecution,
        LabHistory,
        LabReport,
        LabRequest,
    )
    from app.modules.matters.models import (
        DepartmentMatter,
        MatterHistory,
        MatterRouting,
    )
    from app.modules.sales.models import FulfillmentTask

    session.exec(
        delete(FulfillmentTask).where(
            col(FulfillmentTask.kind).in_(["feedback", "laboratory", "matter"])
        )
    )
    for model in (
        MatterHistory,
        DepartmentMatter,
        MatterRouting,
        LabReport,
        LabExecution,
        LabHistory,
        LabRequest,
        FeedbackHistory,
        BusinessFeedback,
        ServiceRouting,
        InboxNotice,
        ShippingEvent,
        ServiceSupplement,
        ServiceProduct,
        ServiceRecord,
    ):
        session.exec(delete(model))
    session.commit()
