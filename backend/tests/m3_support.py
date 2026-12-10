from sqlmodel import Session, delete

from app.modules.inventory.models import (
    StockBalance,
    StockDocument,
    StockLedger,
    StockLine,
    Warehouse,
)


def clear_m3(session: Session) -> None:
    from tests.m4_support import clear_m4

    clear_m4(session)
    from app.modules.production.models import ProductionRecord, WorkOrder

    for model in (
        StockLedger,
        StockBalance,
        StockLine,
        StockDocument,
        ProductionRecord,
        WorkOrder,
        Warehouse,
    ):
        session.exec(delete(model))
    session.commit()
