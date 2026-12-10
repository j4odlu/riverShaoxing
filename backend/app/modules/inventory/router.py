import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.api.deps import CurrentUser, SessionDep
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
    WarehouseInput,
)
from app.modules.inventory.policy import warehouse_access, warehouse_filter
from app.modules.inventory.service import document_lines, post_document, save_document
from app.modules.organization.models import Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.organization.service import commit
from app.modules.sales.models import OrderAction

router = APIRouter(prefix="/inventory", tags=["inventory"])


class StockView(BaseModel):
    id: uuid.UUID
    code: str
    warehouse_id: uuid.UUID
    work_order_id: uuid.UUID | None
    shipment_id: uuid.UUID | None = None
    original_issue_id: uuid.UUID | None
    kind: str
    business_date: date
    source_description: str
    status: str
    created_by: uuid.UUID
    created_at: datetime
    confirmed_at: datetime | None
    reversal_reason: str
    version: int
    lines: list[StockLine]


class StockPage(BaseModel):
    data: list[StockView]
    count: int


class BalanceView(BaseModel):
    warehouse_id: uuid.UUID
    warehouse_name: str
    item_id: uuid.UUID
    item_code: str
    item_name: str
    unit_name: str
    quantity: Decimal
    available: Decimal


class BalancePage(BaseModel):
    data: list[BalanceView]
    count: int


class LedgerPage(BaseModel):
    data: list[StockLedger]
    count: int


class ReconcileRow(BaseModel):
    warehouse_id: uuid.UUID
    item_id: uuid.UUID
    balance: Decimal
    ledger_total: Decimal


class ReconcileResult(BaseModel):
    checked: int
    differences: list[ReconcileRow]


def view_document(session: SessionDep, obj: StockDocument) -> StockView:
    from app.modules.shipping.models import Shipment

    shipment = (
        session.exec(
            select(Shipment).where(col(Shipment.stock_document_id) == obj.id)
        ).first()
        if obj.kind == "sales_issue"
        else None
    )
    return StockView(
        shipment_id=shipment.id if shipment else None,
        **obj.model_dump(exclude={"request_id", "request_hash"}),
        lines=document_lines(session, obj.id),
    )


@router.get("/warehouses", response_model=list[Warehouse])
def warehouses(session: SessionDep, user: CurrentUser) -> list[Warehouse]:
    require(session, user, "inventory.read")
    return list(
        session.exec(
            select(Warehouse)
            .where(warehouse_filter(session, user))
            .order_by(col(Warehouse.code))
        ).all()
    )


@router.get("/managers")
def managers(session: SessionDep, user: CurrentUser) -> list[dict[str, Any]]:
    require(session, user, "inventory.manage")
    return [
        {"id": e.id, "name": e.name}
        for e in session.exec(
            select(Employee).where(col(Employee.is_active).is_(True))
        ).all()
    ]  # noqa: E712


@router.post("/warehouses", response_model=Warehouse)
def create_warehouse(
    data: WarehouseInput, session: SessionDep, user: CurrentUser
) -> Warehouse:
    return save_warehouse(None, data, session, user)


@router.put("/warehouses/{warehouse_id}", response_model=Warehouse)
def save_warehouse(
    warehouse_id: uuid.UUID | None,
    data: WarehouseInput,
    session: SessionDep,
    user: CurrentUser,
) -> Warehouse:
    require(session, user, "inventory.manage")
    manager = session.get(Employee, data.manager_id)
    if not manager or not manager.is_active:
        raise HTTPException(422, "仓库负责人不存在或已停用")
    obj = (
        warehouse_access(session, user, warehouse_id, "inventory.manage", lock=True)
        if warehouse_id
        else None
    )
    employee = employee_for(session, user)
    scopes = {
        r.customer_scope
        for r in roles_for(session, user)
        if "inventory.manage" in r.permissions
    }
    if (
        not user.is_superuser
        and "all" not in scopes
        and not (
            employee
            and (
                (
                    "department" in scopes
                    and employee.department_id == manager.department_id
                )
                or ("own" in scopes and employee.id == manager.id)
            )
        )
    ):
        raise HTTPException(403, "仓库归属超出授权范围")
    if obj and not data.is_active:
        from app.modules.shipping.dispatch_models import DispatchDeadline

        if session.exec(
            select(DispatchDeadline).where(
                col(DispatchDeadline.warehouse_id) == obj.id,
                col(DispatchDeadline.state) == "active",
            )
        ).first():
            raise HTTPException(409, "仓库存在计时中的待发货任务，不能停用")
        if (
            session.exec(
                select(StockBalance).where(
                    col(StockBalance.warehouse_id) == obj.id,
                    col(StockBalance.quantity) != 0,
                )
            ).first()
            or session.exec(
                select(StockDocument).where(
                    col(StockDocument.warehouse_id) == obj.id,
                    col(StockDocument.status) == "draft",
                )
            ).first()
        ):
            raise HTTPException(409, "仓库存在库存或未处理草稿，不能停用")
    before = obj.model_dump(mode="json") if obj else {}
    obj = obj or Warehouse(
        code=data.code.upper(),
        name=data.name,
        warehouse_type=data.warehouse_type,
        manager_id=data.manager_id,
        department_id=manager.department_id,
    )
    obj.sqlmodel_update(data.model_dump())
    obj.code, obj.department_id = data.code.upper(), manager.department_id
    from app.models import get_datetime_utc

    obj.updated_at = get_datetime_utc()
    session.add(obj)
    record(
        session,
        user,
        "warehouse.save",
        "warehouse",
        obj.id,
        obj.code,
        before,
        obj.model_dump(mode="json"),
    )
    commit(session)
    session.refresh(obj)
    return obj


@router.get("/documents", response_model=StockPage)
def documents(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> StockPage:
    require(session, user, "inventory.read")
    wh = select(col(Warehouse.id)).where(warehouse_filter(session, user))
    conditions: list[ColumnElement[bool]] = [col(StockDocument.warehouse_id).in_(wh)]
    if search:
        conditions.append(
            col(StockDocument.code).ilike(
                "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
            )
        )
    count = session.exec(
        select(func.count()).select_from(StockDocument).where(*conditions)
    ).one()
    rows = session.exec(
        select(StockDocument)
        .where(*conditions)
        .order_by(col(StockDocument.created_at).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return StockPage(data=[view_document(session, r) for r in rows], count=count)


@router.get("/documents/{document_id}", response_model=StockView)
def document(
    document_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> StockView:
    obj = session.get(StockDocument, document_id)
    if not obj:
        raise HTTPException(404, "库存单据不存在")
    warehouse_access(session, user, obj.warehouse_id)
    return view_document(session, obj)


@router.post("/documents", response_model=StockView)
def create_document(
    data: StockCreate, session: SessionDep, user: CurrentUser
) -> StockView:
    return view_document(session, save_document(session, user, data))


@router.put("/documents/{document_id}", response_model=StockView)
def update_document(
    document_id: uuid.UUID, data: StockUpdate, session: SessionDep, user: CurrentUser
) -> StockView:
    return view_document(session, save_document(session, user, data, document_id))


@router.post("/documents/{document_id}/confirm", response_model=StockView)
def confirm(
    document_id: uuid.UUID, data: OrderAction, session: SessionDep, user: CurrentUser
) -> StockView:
    return view_document(
        session, post_document(session, user, document_id, data.version)
    )


@router.post("/documents/{document_id}/reverse", response_model=StockView)
def reverse(
    document_id: uuid.UUID, data: OrderAction, session: SessionDep, user: CurrentUser
) -> StockView:
    if not data.reason.strip():
        raise HTTPException(422, "请填写冲销原因")
    obj = post_document(session, user, document_id, data.version, True, data.reason)
    return view_document(session, obj)


@router.get("/balances", response_model=BalancePage)
def balances(
    session: SessionDep,
    user: CurrentUser,
    search: str = Query("", max_length=100),
    warehouse_id: uuid.UUID | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> BalancePage:
    require(session, user, "inventory.read")
    query = (
        select(StockBalance, Warehouse, CatalogItem, UnitOfMeasure)
        .join(Warehouse, col(Warehouse.id) == col(StockBalance.warehouse_id))
        .join(CatalogItem, col(CatalogItem.id) == col(StockBalance.item_id))
        .join(UnitOfMeasure, col(UnitOfMeasure.id) == col(CatalogItem.unit_id))
        .where(warehouse_filter(session, user))
    )
    if warehouse_id:
        query = query.where(col(Warehouse.id) == warehouse_id)
    if search:
        from sqlalchemy import or_

        value = "%" + search.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(
            or_(col(CatalogItem.code).ilike(value), col(CatalogItem.name).ilike(value))
        )
    count = session.exec(select(func.count()).select_from(query.subquery())).one()
    rows = session.exec(
        query.order_by(col(Warehouse.code), col(CatalogItem.code))
        .offset(offset)
        .limit(limit)
    ).all()
    return BalancePage(
        data=[
            BalanceView(
                warehouse_id=w.id,
                warehouse_name=w.name,
                item_id=i.id,
                item_code=i.code,
                item_name=i.name,
                unit_name=u.name,
                quantity=b.quantity,
                available=b.quantity,
            )
            for b, w, i, u in rows
        ],
        count=count,
    )


@router.get("/ledger", response_model=LedgerPage)
def ledger(
    session: SessionDep,
    user: CurrentUser,
    warehouse_id: uuid.UUID | None = None,
    item_id: uuid.UUID | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> LedgerPage:
    require(session, user, "inventory.read")
    conditions: list[ColumnElement[bool]] = [
        col(StockLedger.warehouse_id).in_(
            select(col(Warehouse.id)).where(warehouse_filter(session, user))
        )
    ]
    if warehouse_id:
        conditions.append(col(StockLedger.warehouse_id) == warehouse_id)
    if item_id:
        conditions.append(col(StockLedger.item_id) == item_id)
    count = session.exec(
        select(func.count()).select_from(StockLedger).where(*conditions)
    ).one()
    return LedgerPage(
        data=list(
            session.exec(
                select(StockLedger)
                .where(*conditions)
                .order_by(col(StockLedger.occurred_at).desc(), col(StockLedger.id))
                .offset(offset)
                .limit(limit)
            ).all()
        ),
        count=count,
    )


@router.get("/reconcile", response_model=ReconcileResult)
def reconcile(session: SessionDep, user: CurrentUser) -> ReconcileResult:
    require(session, user, "inventory.read")
    wh = select(col(Warehouse.id)).where(warehouse_filter(session, user))
    from app.core.db import engine

    with engine.connect().execution_options(
        isolation_level="REPEATABLE READ"
    ) as connection:
        with Session(connection) as snapshot_session:
            return reconcile_snapshot(snapshot_session, wh)


def reconcile_snapshot(session: Session, wh: Any) -> ReconcileResult:
    balances_by_pair = {
        (r.warehouse_id, r.item_id): r.quantity
        for r in session.exec(
            select(StockBalance).where(col(StockBalance.warehouse_id).in_(wh))
        ).all()
    }
    totals: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {}
    for r in session.exec(
        select(StockLedger).where(col(StockLedger.warehouse_id).in_(wh))
    ).all():
        key = (r.warehouse_id, r.item_id)
        totals[key] = totals.get(key, Decimal("0")) + r.direction * r.quantity
    pairs = set(balances_by_pair) | set(totals)
    return ReconcileResult(
        checked=len(pairs),
        differences=[
            ReconcileRow(
                warehouse_id=w,
                item_id=i,
                balance=balances_by_pair.get((w, i), Decimal("0")),
                ledger_total=totals.get((w, i), Decimal("0")),
            )
            for w, i in pairs
            if balances_by_pair.get((w, i), Decimal("0"))
            != totals.get((w, i), Decimal("0"))
        ],
    )
