from sqlmodel import Session, delete

from app.modules.shipping.models import Shipment, ShipmentLine, ShippingEvent


def clear_m4(session: Session) -> None:
    from tests.m5_support import clear_m5

    clear_m5(session)
    from app.modules.finance.models import (
        Expense,
        FinancialAllocation,
        FinancialBusiness,
        Payment,
    )
    from app.modules.shipping.dispatch_models import DispatchDeadline, InboxNotice
    from app.modules.shipping.logistics_models import Tracking

    for model in (
        Payment,
        Expense,
        FinancialAllocation,
        FinancialBusiness,
        InboxNotice,
        DispatchDeadline,
        Tracking,
        ShippingEvent,
        ShipmentLine,
        Shipment,
    ):
        session.exec(delete(model))
    session.commit()
