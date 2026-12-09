import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record
from app.modules.catalog.models import (
    CatalogInput,
    CatalogItem,
    CatalogUpdate,
    DictionaryInput,
    ItemCategory,
    UnitOfMeasure,
)
from app.modules.catalog.service import save_item
from app.modules.organization.models import Department
from app.modules.organization.policy import require
from app.modules.organization.service import commit
from app.modules.sales.models import OrderRouting, RoutingInput

router = APIRouter(prefix="/catalog", tags=["catalog"])


class CatalogPage(BaseModel):
    data: list[CatalogItem]
    count: int


class Dictionaries(BaseModel):
    categories: list[ItemCategory]
    units: list[UnitOfMeasure]


class RoutingView(BaseModel):
    routing: OrderRouting | None
    departments: list[Department]


@router.get("/dictionaries", response_model=Dictionaries)
def dictionaries(session: SessionDep, user: CurrentUser) -> dict[str, Any]:
    require(session, user, "catalog.read")
    return {
        "categories": session.exec(
            select(ItemCategory).order_by(col(ItemCategory.name))
        ).all(),
        "units": session.exec(
            select(UnitOfMeasure).order_by(col(UnitOfMeasure.name))
        ).all(),
    }


@router.post("/dictionaries/{kind}", response_model=ItemCategory | UnitOfMeasure)
def create_dictionary(
    kind: Literal["categories", "units"],
    data: DictionaryInput,
    session: SessionDep,
    user: CurrentUser,
) -> ItemCategory | UnitOfMeasure:
    return save_dictionary(kind, None, data, session, user)


@router.put(
    "/dictionaries/{kind}/{object_id}", response_model=ItemCategory | UnitOfMeasure
)
def save_dictionary(
    kind: Literal["categories", "units"],
    object_id: uuid.UUID | None,
    data: DictionaryInput,
    session: SessionDep,
    user: CurrentUser,
) -> ItemCategory | UnitOfMeasure:
    require(session, user, "catalog.manage")
    obj: ItemCategory | UnitOfMeasure | None
    if kind == "categories":
        obj = (
            session.get(ItemCategory, object_id)
            if object_id
            else ItemCategory(name=data.name)
        )
    else:
        obj = (
            session.get(UnitOfMeasure, object_id)
            if object_id
            else UnitOfMeasure(name=data.name)
        )
    if not obj:
        raise HTTPException(404, "分类或单位不存在")
    if kind == "units" and object_id and data.name != obj.name:
        from app.modules.inventory.models import StockLine
        from app.modules.sales.models import SalesOrderLine

        item_ids = select(col(CatalogItem.id)).where(
            col(CatalogItem.unit_id) == object_id
        )
        if (
            session.exec(
                select(StockLine).where(col(StockLine.unit_id) == object_id)
            ).first()
            or session.exec(
                select(SalesOrderLine).where(col(SalesOrderLine.item_id).in_(item_ids))
            ).first()
        ):
            raise HTTPException(409, "单位已有业务引用，不能改变名称含义")
    before = obj.model_dump(mode="json") if object_id else {}
    obj.sqlmodel_update(data.model_dump())
    session.add(obj)
    record(
        session,
        user,
        "catalog.dictionary.save",
        kind,
        obj.id,
        obj.name,
        before,
        obj.model_dump(mode="json"),
    )
    commit(session)
    session.refresh(obj)
    return obj


@router.get("/routing", response_model=RoutingView)
def routing(session: SessionDep, user: CurrentUser) -> dict[str, Any]:
    require(session, user, "catalog.manage")
    return {
        "routing": session.get(OrderRouting, 1),
        "departments": session.exec(
            select(Department).order_by(col(Department.name))
        ).all(),
    }


@router.put("/routing", response_model=OrderRouting)
def save_routing(
    data: RoutingInput, session: SessionDep, user: CurrentUser
) -> OrderRouting:
    require(session, user, "catalog.manage")
    if data.production_department_id == data.warehouse_department_id or any(
        not session.get(Department, d)
        for d in (data.production_department_id, data.warehouse_department_id)
    ):
        raise HTTPException(422, "请选择两个有效且不同的责任部门")
    obj = session.get(OrderRouting, 1)
    before = obj.model_dump(mode="json") if obj else {}
    obj = obj or OrderRouting(**data.model_dump())
    obj.sqlmodel_update(data.model_dump())
    session.add(obj)
    record(
        session,
        user,
        "orders.routing.save",
        "order_routing",
        data.production_department_id,
        "订单任务部门配置",
        before,
        obj.model_dump(mode="json"),
    )
    commit(session)
    session.refresh(obj)
    return obj


@router.get("/items", response_model=CatalogPage)
def items(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=200),
    category_id: uuid.UUID | None = None,
    active: bool | None = None,
    sellable: bool | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> CatalogPage:
    require(session, user, "catalog.read")
    conditions = []
    if search:
        value = (
            "%"
            + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            + "%"
        )
        conditions.append(
            or_(
                col(CatalogItem.code).ilike(value),
                col(CatalogItem.name).ilike(value),
                col(CatalogItem.specification).ilike(value),
            )
        )
    if category_id:
        conditions.append(col(CatalogItem.category_id) == category_id)
    if active is not None:
        conditions.append(col(CatalogItem.is_active) == active)
    if sellable is not None:
        conditions.append(col(CatalogItem.is_sellable) == sellable)
    count = session.exec(
        select(func.count()).select_from(CatalogItem).where(*conditions)
    ).one()
    rows = session.exec(
        select(CatalogItem)
        .where(*conditions)
        .order_by(col(CatalogItem.created_at).desc(), col(CatalogItem.id))
        .offset(offset)
        .limit(limit)
    ).all()
    return CatalogPage(data=list(rows), count=count)


@router.post("/items", response_model=CatalogItem)
def create_item(
    data: CatalogInput, session: SessionDep, user: CurrentUser
) -> CatalogItem:
    return save_item(session, user, data)


@router.get("/items/{item_id}/audit", response_model=list[AuditLog])
def item_audit(
    item_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[AuditLog]:
    require(session, user, "catalog.read")
    if not session.get(CatalogItem, item_id):
        raise HTTPException(404, "物品不存在")
    return list(
        session.exec(
            select(AuditLog)
            .where(
                col(AuditLog.object_type) == "catalog_item",
                col(AuditLog.object_id) == item_id,
            )
            .order_by(col(AuditLog.occurred_at).desc())
            .limit(100)
        ).all()
    )


@router.put("/items/{item_id}", response_model=CatalogItem)
def update_item(
    item_id: uuid.UUID, data: CatalogUpdate, session: SessionDep, user: CurrentUser
) -> CatalogItem:
    return save_item(session, user, data, item_id)
