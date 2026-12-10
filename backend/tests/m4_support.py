from sqlmodel import Session, delete

from app.modules.shipping.models import Shipment, ShipmentLine, ShippingEvent


def clear_m4(session: Session) -> None:
    for model in (ShippingEvent, ShipmentLine, Shipment):
        session.exec(delete(model))
    session.commit()
