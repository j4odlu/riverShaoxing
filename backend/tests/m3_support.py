from sqlmodel import Session, delete

from app.modules.inventory.models import (
    StockBalance,
    StockDocument,
    StockLedger,
    StockLine,
    Warehouse,
)


def clear_m3(session: Session) -> None:
    for model in (StockLedger, StockBalance, StockLine, StockDocument, Warehouse):
        session.exec(delete(model))
    session.commit()
