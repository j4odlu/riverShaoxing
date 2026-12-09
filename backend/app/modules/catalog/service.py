import uuid

from fastapi import HTTPException
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.catalog.models import (
    CatalogInput,
    CatalogItem,
    CatalogUpdate,
    ItemCategory,
    UnitOfMeasure,
)
from app.modules.organization.policy import require
from app.modules.organization.service import commit


def save_item(
    session: Session, user: User, data: CatalogInput, item_id: uuid.UUID | None = None
) -> CatalogItem:
    require(session, user, "catalog.manage")
    obj = (
        session.exec(
            select(CatalogItem).where(col(CatalogItem.id) == item_id).with_for_update()
        ).first()
        if item_id
        else None
    )
    if item_id and not obj:
        raise HTTPException(404, "物品不存在")
    if obj and isinstance(data, CatalogUpdate) and obj.version != data.version:
        raise HTTPException(409, "物品已被修改，请刷新")
    category = session.get(ItemCategory, data.category_id)
    unit = session.get(UnitOfMeasure, data.unit_id)
    if (
        not category
        or not unit
        or (data.is_active and (not category.is_active or not unit.is_active))
    ):
        raise HTTPException(422, "分类或单位不存在或已停用")
    if obj:
        from app.modules.inventory.models import StockBalance, StockLedger
        from app.modules.sales.models import SalesOrderLine

        if data.unit_id != obj.unit_id and (
            session.exec(
                select(StockLedger).where(col(StockLedger.item_id) == obj.id)
            ).first()
            or session.exec(
                select(SalesOrderLine).where(col(SalesOrderLine.item_id) == obj.id)
            ).first()
        ):
            raise HTTPException(409, "物品已有交易或库存流水，不能改变基础单位")
        if (
            not data.is_stocked
            and session.exec(
                select(StockBalance).where(
                    col(StockBalance.item_id) == obj.id, col(StockBalance.quantity) != 0
                )
            ).first()
        ):
            raise HTTPException(409, "物品仍有库存，不能关闭库存管理")
    before = obj.model_dump(mode="json") if obj else {}
    values = data.model_dump(exclude={"version"})
    values["code"] = data.code.upper()
    if obj:
        obj.sqlmodel_update(values)
        obj.updated_at = get_datetime_utc()
        obj.version += 1
    else:
        obj = CatalogItem(**values, created_by=user.id)
    session.add(obj)
    record(
        session,
        user,
        "catalog.save",
        "catalog_item",
        obj.id,
        obj.code,
        before,
        obj.model_dump(mode="json"),
    )
    commit(session)
    session.refresh(obj)
    return obj
