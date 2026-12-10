import hashlib
import json
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.models import get_datetime_utc
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record
from app.modules.inventory.models import StockDocument
from app.modules.sales.models import SalesOrder
from app.modules.shipping.logistics_models import (
    Tracking,
    TrackingCreate,
    TrackingUpdate,
)
from app.modules.shipping.models import ShippingEvent
from app.modules.shipping.policy import shipment_access

router = APIRouter(tags=["logistics"])


class TrackingView(BaseModel):
    id: uuid.UUID
    shipment_id: uuid.UUID
    carrier: str
    tracking_number: str
    contact: str
    status: str
    shipping_at: datetime | None
    expected_at: datetime | None
    signed_at: datetime | None
    handoff_at: datetime | None
    notes: str
    created_at: datetime
    updated_at: datetime
    version: int


def tracking_view(obj: Tracking) -> TrackingView:
    return TrackingView.model_validate(obj, from_attributes=True)


def save_tracking(
    session: SessionDep,
    user: CurrentUser,
    shipment_id: uuid.UUID,
    data: TrackingCreate | TrackingUpdate,
    tracking_id: uuid.UUID | None = None,
) -> Tracking:
    shipment = shipment_access(session, user, shipment_id, "logistics.manage")
    session.exec(
        select(SalesOrder)
        .where(col(SalesOrder.id) == shipment.order_id)
        .with_for_update()
    ).one()
    document = session.exec(
        select(StockDocument)
        .where(col(StockDocument.id) == shipment.stock_document_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if document.status != "confirmed":
        raise HTTPException(409, "只有有效已确认发货可维护物流")
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    if isinstance(data, TrackingCreate):
        existing = session.exec(
            select(Tracking).where(col(Tracking.request_id) == data.request_id)
        ).first()
        if existing:
            if (
                existing.shipment_id != shipment.id
                or existing.created_by != user.id
                or existing.request_hash != digest
            ):
                raise HTTPException(409, "物流请求标识被不同内容使用")
            return existing
        obj = Tracking(
            shipment_id=shipment.id,
            request_id=data.request_id,
            request_hash=digest,
            created_by=user.id,
            **data.model_dump(exclude={"request_id"}),
        )
        before = {}
    else:
        update_obj = session.exec(
            select(Tracking)
            .where(col(Tracking.id) == tracking_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()
        if not update_obj or update_obj.shipment_id != shipment.id:
            raise HTTPException(404, "物流记录不存在")
        obj = update_obj
        if obj.version != data.version:
            raise HTTPException(409, "物流已被其他人员更新，请刷新")
        if obj.handoff_at and data.status == "cancelled":
            raise HTTPException(409, "已实际交物流不能按登记错误直接取消")
        before = obj.model_dump(mode="json", exclude={"request_id", "request_hash"})
        obj.sqlmodel_update(data.model_dump(exclude={"version", "reason"}))
        obj.version += 1
    obj.handoff_at = obj.handoff_at or obj.shipping_at
    obj.updated_at = get_datetime_utc()
    session.add(obj)
    record(
        session,
        user,
        "logistics.save",
        "logistics",
        obj.id,
        obj.tracking_number,
        before,
        {
            **obj.model_dump(mode="json", exclude={"request_id", "request_hash"}),
            **({"reason": data.reason} if isinstance(data, TrackingUpdate) else {}),
        },
    )
    session.add(
        ShippingEvent(
            shipment_id=shipment.id, kind=f"logistics:{obj.id.hex}:{obj.version}"
        )
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "物流公司/运单或请求重复，已回滚")
    session.refresh(obj)
    return obj


@router.get("/shipments/{shipment_id}/tracking", response_model=list[TrackingView])
def list_tracking(
    shipment_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[TrackingView]:
    shipment_access(session, user, shipment_id)
    return [
        tracking_view(r)
        for r in session.exec(
            select(Tracking)
            .where(col(Tracking.shipment_id) == shipment_id)
            .order_by(col(Tracking.created_at))
        ).all()
    ]


@router.post("/shipments/{shipment_id}/tracking", response_model=TrackingView)
def create_tracking(
    shipment_id: uuid.UUID, data: TrackingCreate, session: SessionDep, user: CurrentUser
) -> TrackingView:
    return tracking_view(save_tracking(session, user, shipment_id, data))


@router.put("/tracking/{tracking_id}", response_model=TrackingView)
def update_tracking(
    tracking_id: uuid.UUID, data: TrackingUpdate, session: SessionDep, user: CurrentUser
) -> TrackingView:
    obj = session.get(Tracking, tracking_id)
    if not obj:
        raise HTTPException(404, "物流记录不存在")
    return tracking_view(
        save_tracking(session, user, obj.shipment_id, data, tracking_id)
    )


@router.get("/tracking/{tracking_id}/audit", response_model=list[AuditLog])
def tracking_audit(
    tracking_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    obj = session.get(Tracking, tracking_id)
    if not obj:
        raise HTTPException(404, "物流记录不存在")
    shipment_access(session, user, obj.shipment_id)
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_type) == "logistics",
                col(AuditLog.object_id) == obj.id,
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )
