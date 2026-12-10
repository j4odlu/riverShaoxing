import hashlib
import json
import uuid
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem, UnitOfMeasure
from app.modules.inventory.models import (
    StockBalance,
    StockCreate,
    StockDocument,
    StockLedger,
    StockLine,
    StockUpdate,
    Warehouse,
)
from app.modules.inventory.policy import warehouse_access


def stock_permission(kind: str) -> str:
    if kind == "sales_issue":
        return "shipments.confirm"
    if kind not in {"receipt", "adjust_in", "adjust_out", "material_issue", "material_return", "finished_receipt"}:
        raise HTTPException(422, "未知库存业务类型")
    return (
        "inventory.adjust"
        if kind.startswith("adjust_")
        else "inventory.issue"
        if kind == "material_issue"
        else "inventory.receipt"
    )


def document_lines(session: Session, document_id: uuid.UUID) -> list[StockLine]:
    return list(
        session.exec(
            select(StockLine)
            .where(col(StockLine.document_id) == document_id)
            .order_by(col(StockLine.item_id), col(StockLine.id))
        ).all()
    )


def save_document(
    session: Session,
    user: User,
    data: StockCreate | StockUpdate,
    document_id: uuid.UUID | None = None,
) -> StockDocument:
    obj = (
        session.exec(
            select(StockDocument)
            .where(col(StockDocument.id) == document_id)
            .with_for_update()
        ).first()
        if document_id
        else None
    )
    if document_id:
        if not obj:
            raise HTTPException(404, "库存单据不存在")
        warehouse_access(session, user, obj.warehouse_id, stock_permission(obj.kind))
        if (
            obj.status != "draft"
            or not isinstance(data, StockUpdate)
            or obj.version != data.version
            or obj.kind not in ("receipt", "adjust_in", "adjust_out")
        ):
            raise HTTPException(409, "仅当前版本的普通库存草稿可编辑")
    warehouse = warehouse_access(
        session, user, data.warehouse_id, stock_permission(data.kind), lock=True
    )
    if not warehouse.is_active:
        raise HTTPException(422, "仓库已停用")
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    if isinstance(data, StockCreate):
        existing = session.exec(
            select(StockDocument).where(
                col(StockDocument.request_id) == data.request_id
            )
        ).first()
        if existing:
            if existing.created_by != user.id or existing.request_hash != digest:
                raise HTTPException(409, "请求标识已被其他内容使用")
            warehouse_access(
                session, user, existing.warehouse_id, stock_permission(existing.kind)
            )
            return existing
    if obj is None:
        assert isinstance(data, StockCreate)
        obj = StockDocument(
            code=data.code.upper(),
            warehouse_id=data.warehouse_id,
            kind=data.kind,
            business_date=data.business_date,
            source_description=data.source_description,
            created_by=user.id,
            request_id=data.request_id,
            request_hash=digest,
        )
    with session.no_autoflush:
        lines = []
        for line in data.lines:
            item = session.get(CatalogItem, line.item_id)
            unit = session.get(UnitOfMeasure, item.unit_id) if item else None
            if (
                not item
                or not item.is_active
                or not item.is_stocked
                or not unit
                or not unit.is_active
            ):
                raise HTTPException(422, "物品未启用库存管理或单位无效")
            lines.append(
                StockLine(
                    document_id=obj.id,
                    item_id=item.id,
                    item_code=item.code,
                    item_name=item.name,
                    unit_id=item.unit_id,
                    unit_name=unit.name,
                    quantity=line.quantity,
                )
            )
    if document_id:
        obj.sqlmodel_update(data.model_dump(exclude={"version", "lines"}))
        obj.code = data.code.upper()
        obj.version += 1
    session.add(obj)
    try:
        session.flush()
        if document_id:
            session.exec(delete(StockLine).where(col(StockLine.document_id) == obj.id))
        for stock_line in lines:
            session.add(stock_line)
        record(
            session,
            user,
            "stock.draft",
            "stock_document",
            obj.id,
            obj.code,
            {},
            {"kind": obj.kind, "source": obj.source_description},
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "库存单据编号或请求重复")
    session.refresh(obj)
    return obj


def apply_movement(
    session: Session, user: User, document: StockDocument, reverse: bool = False
) -> None:
    """The ONLY writer of stock balances. Caller owns transaction and document lock.

    Lock warehouse first, then all items/balances in UUID order. Upsert handles first-row races.
    Never commits: source status, stock, ledger and audit must commit atomically in caller.
    """
    warehouse = session.exec(
        select(Warehouse)
        .where(Warehouse.id == document.warehouse_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if not warehouse.is_active:
        raise HTTPException(422, "仓库已停用")
    lines = document_lines(session, document.id)
    if not lines:
        raise HTTPException(422, "库存单据无明细")
    items = {
        item.id: item
        for item in session.exec(
            select(CatalogItem)
            .where(col(CatalogItem.id).in_({line.item_id for line in lines}))
            .order_by(col(CatalogItem.id))
            # PostgreSQL FOR NO KEY UPDATE serializes business attributes while
            # allowing FK KEY SHARE from concurrent drafts in other warehouses.
            .with_for_update(key_share=True)
        ).all()
    }
    stock_permission(document.kind)  # Reject unknown source types before any balance write.
    direction = -1 if document.kind in ("adjust_out", "material_issue", "sales_issue") else 1
    if reverse:
        direction *= -1
    for line in lines:
        item = items.get(line.item_id)
        if (
            not item
            or item.unit_id != line.unit_id
            or (not reverse and (not item.is_active or not item.is_stocked))
        ):
            raise HTTPException(422, "物品库存属性或基础单位发生变化，请核实单据")
        session.execute(
            insert(StockBalance)
            .values(warehouse_id=warehouse.id, item_id=item.id, quantity=Decimal("0"))
            .on_conflict_do_nothing(index_elements=["warehouse_id", "item_id"])
        )
        balance = session.exec(
            select(StockBalance)
            .where(
                col(StockBalance.warehouse_id) == warehouse.id,
                col(StockBalance.item_id) == item.id,
            )
            .with_for_update()
        ).one()
        before = balance.quantity
        after = before + direction * line.quantity
        if after < 0:
            raise HTTPException(409, "库存不足，禁止负库存或本次冲销")
        if after > Decimal("99999999999999.9999"):
            raise HTTPException(422, "库存超出数量上限")
        original = (
            session.exec(
                select(StockLedger).where(
                    col(StockLedger.line_id) == line.id,
                    col(StockLedger.is_reversal).is_(False),
                )
            ).first()
            if reverse
            else None
        )  # noqa: E712
        if reverse and not original:
            raise HTTPException(409, "找不到可冲销的原流水")
        balance.quantity = after
        session.add(balance)
        session.add(
            StockLedger(
                code=f"SL-{uuid.uuid4().hex}",
                document_id=document.id,
                line_id=line.id,
                warehouse_id=warehouse.id,
                item_id=item.id,
                business_type="reversal" if reverse else document.kind,
                source_code=document.code,
                direction=direction,
                quantity=line.quantity,
                before_quantity=before,
                after_quantity=after,
                unit_name=line.unit_name,
                actor_id=user.id,
                is_reversal=reverse,
                reversal_of=original.id if original else None,
                notes=(
                    document.reversal_reason if reverse else document.source_description
                ),
            )
        )
        session.flush()


def post_document(
    session: Session,
    user: User,
    document_id: uuid.UUID,
    version: int,
    reverse: bool = False,
    reason: str = "",
) -> StockDocument:
    obj = session.exec(
        select(StockDocument)
        .where(col(StockDocument.id) == document_id)
        .with_for_update()
    ).first()
    if not obj:
        raise HTTPException(404, "库存单据不存在")
    warehouse_access(
        session,
        user,
        obj.warehouse_id,
        "inventory.reverse" if reverse else stock_permission(obj.kind),
    )
    if obj.kind not in ("receipt", "adjust_in", "adjust_out"):
        raise HTTPException(409, "生产关联单据必须从生产业务办理")
    target, expected = ("reversed", "confirmed") if reverse else ("confirmed", "draft")
    if obj.status == target:
        return obj
    if obj.status != expected or obj.version != version:
        raise HTTPException(409, "库存单据状态或版本不允许此操作")
    try:
        if reverse:
            obj.reversal_reason = reason
        apply_movement(session, user, obj, reverse)
        obj.status, obj.version = target, obj.version + 1
        if not reverse:
            obj.confirmed_at = get_datetime_utc()
        session.add(obj)
        record(
            session,
            user,
            "stock.reverse" if reverse else "stock.confirm",
            "stock_document",
            obj.id,
            obj.code,
            {"status": expected},
            {"status": target, "reason": reason},
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "库存事务冲突，操作已回滚")
    session.refresh(obj)
    return obj
