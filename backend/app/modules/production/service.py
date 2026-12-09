import hashlib
import json
import uuid
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem, UnitOfMeasure
from app.modules.inventory.models import StockDocument, StockLine, Warehouse
from app.modules.inventory.policy import warehouse_access
from app.modules.inventory.service import (
    apply_movement,
    document_lines,
    stock_permission,
)
from app.modules.organization.models import Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.organization.service import commit
from app.modules.production.models import (
    FinishedReceiptCreate,
    MaterialCreate,
    ProductionRecord,
    RecordCreate,
    WorkOrder,
    WorkOrderCreate,
)
from app.modules.production.policy import work_access
from app.modules.sales.models import FulfillmentTask, SalesOrder, SalesOrderLine


def create_work_order(session: Session, user: User, data: WorkOrderCreate) -> WorkOrder:
    require(session, user, "production.manage")
    line = session.get(SalesOrderLine, data.order_line_id)
    if not line:
        raise HTTPException(404, "订单明细不存在")
    order = session.exec(
        select(SalesOrder).where(col(SalesOrder.id) == line.order_id).with_for_update()
    ).one()
    task = session.exec(
        select(FulfillmentTask).where(
            col(FulfillmentTask.order_id) == order.id,
            col(FulfillmentTask.kind) == "production",
        )
    ).first()
    employee = employee_for(session, user)
    scopes = {
        r.customer_scope
        for r in roles_for(session, user)
        if "production.manage" in r.permissions
    }
    owner = session.get(Employee, data.owner_id)
    if (
        not task
        or not owner
        or not owner.is_active
        or owner.department_id != task.department_id
    ):
        raise HTTPException(422, "生产任务或责任人无效")
    if (
        not user.is_superuser
        and "all" not in scopes
        and not (
            employee
            and (
                (
                    "department" in scopes
                    and employee.department_id == task.department_id
                )
                or (
                    "own" in scopes
                    and owner.id == employee.id
                    and employee.department_id == task.department_id
                )
            )
        )
    ):
        raise HTTPException(404, "生产任务不在授权部门")
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    existing = session.exec(
        select(WorkOrder).where(col(WorkOrder.request_id) == data.request_id)
    ).first()
    if existing:
        if existing.created_by != user.id or existing.request_hash != digest:
            raise HTTPException(409, "请求标识被不同内容使用")
        return work_access(session, user, existing.id, "production.manage")
    if order.status != "confirmed" or task.status == "cancelled":
        raise HTTPException(409, "仅已确认订单可分配生产")
    allocated = session.exec(
        select(func.coalesce(func.sum(col(WorkOrder.planned_quantity)), 0)).where(
            col(WorkOrder.order_line_id) == line.id,
            col(WorkOrder.status) != "cancelled",
        )
    ).one()
    if allocated + data.quantity > line.quantity:
        raise HTTPException(409, "生产计划超过订单未分配数量")
    item = session.get(CatalogItem, line.item_id)
    unit = session.get(UnitOfMeasure, item.unit_id) if item else None
    if (
        not item
        or not item.is_active
        or not item.is_production
        or not item.is_stocked
        or not unit
        or unit.name != line.unit_name
    ):
        raise HTTPException(422, "产品生产/库存属性或交易单位无效")
    obj = WorkOrder(
        code=data.code.upper(),
        request_id=data.request_id,
        request_hash=digest,
        order_line_id=line.id,
        task_id=task.id,
        item_id=item.id,
        item_code=line.item_code,
        item_name=line.item_name,
        specification=line.specification,
        unit_id=item.unit_id,
        unit_name=line.unit_name,
        planned_quantity=data.quantity,
        department_id=task.department_id,
        owner_id=owner.id,
        start_date=data.start_date,
        due_date=data.due_date,
        notes=data.notes,
        created_by=user.id,
    )
    task.status, task.received_by, task.received_at = (
        "received",
        user.id,
        task.received_at or get_datetime_utc(),
    )
    session.add(task)
    session.add(obj)
    record(
        session,
        user,
        "production.create",
        "work_order",
        obj.id,
        obj.code,
        {},
        {"planned_quantity": str(obj.planned_quantity), "status": obj.status},
    )
    commit(session)
    session.refresh(obj)
    return obj


def change_work_order(
    session: Session,
    user: User,
    work_order_id: uuid.UUID,
    action: str,
    version: int,
    reason: str,
) -> WorkOrder:
    obj = work_access(session, user, work_order_id, "production.manage", lock=True)
    target = "released" if action == "release" else "cancelled"
    if obj.status == target:
        return obj
    if (
        obj.version != version
        or (action == "release" and obj.status != "draft")
        or (action == "cancel" and not reason.strip())
    ):
        raise HTTPException(409, "工单版本、状态或取消原因无效")
    if action == "cancel":
        docs = session.exec(
            select(StockDocument).where(col(StockDocument.work_order_id) == obj.id)
        ).all()
        if obj.completed_quantity + obj.rejected_quantity > 0 or any(
            d.status in ("confirmed", "reversed") for d in docs
        ):
            raise HTTPException(409, "工单已有生产或库存历史，不能直接取消")
        for doc in docs:
            doc.status = "cancelled"
            session.add(doc)
    before = obj.status
    obj.status, obj.version = target, obj.version + 1
    session.add(obj)
    record(
        session,
        user,
        f"production.{action}",
        "work_order",
        obj.id,
        obj.code,
        {"status": before},
        {"status": target, "reason": reason},
    )
    commit(session)
    session.refresh(obj)
    return obj


def material_document(
    session: Session, user: User, work_order_id: uuid.UUID, data: MaterialCreate
) -> StockDocument:
    obj = work_access(session, user, work_order_id, "production.manage", lock=True)
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    existing = session.exec(
        select(StockDocument).where(col(StockDocument.request_id) == data.request_id)
    ).first()
    if existing:
        if (
            existing.request_hash != digest
            or existing.created_by != user.id
            or existing.work_order_id != obj.id
        ):
            raise HTTPException(409, "请求标识重复且内容不一致")
        return existing
    if obj.status not in ("released", "in_progress", "partial", "completed") or (
        obj.status == "completed" and data.kind == "material_issue"
    ):
        raise HTTPException(409, "工单未下达或不允许领退料")
    warehouse = session.exec(
        select(Warehouse)
        .where(col(Warehouse.id) == data.warehouse_id)
        .with_for_update()
    ).first()
    if not warehouse or not warehouse.is_active:
        raise HTTPException(422, "仓库无效")
    if data.kind == "material_return":
        original = session.get(StockDocument, data.original_issue_id)
        if (
            not original
            or original.work_order_id != obj.id
            or original.kind != "material_issue"
            or original.status != "confirmed"
            or original.warehouse_id != data.warehouse_id
        ):
            raise HTTPException(422, "退料必须关联同工单、同仓库的有效原领料单")
    doc = StockDocument(
        code=data.code.upper(),
        request_id=data.request_id,
        request_hash=digest,
        warehouse_id=warehouse.id,
        kind=data.kind,
        business_date=data.business_date,
        source_description=data.source_description,
        work_order_id=obj.id,
        original_issue_id=data.original_issue_id,
        created_by=user.id,
    )
    session.add(doc)
    try:
        session.flush()
        for entry in data.lines:
            item = session.get(CatalogItem, entry.item_id)
            unit = session.get(UnitOfMeasure, item.unit_id) if item else None
            if (
                not item
                or not item.is_active
                or not item.is_stocked
                or not item.is_production
                or not unit
                or not unit.is_active
            ):
                raise HTTPException(422, "材料或基础单位不可用")
            session.add(
                StockLine(
                    document_id=doc.id,
                    item_id=item.id,
                    item_code=item.code,
                    item_name=item.name,
                    unit_id=unit.id,
                    unit_name=unit.name,
                    quantity=entry.quantity,
                )
            )
        record(
            session,
            user,
            "production.material.request",
            "stock_document",
            doc.id,
            doc.code,
            {},
            {"kind": doc.kind, "source": obj.code},
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "领退料单号或请求重复")
    session.refresh(doc)
    return doc


def post_material(
    session: Session,
    user: User,
    document_id: uuid.UUID,
    version: int,
    reverse: bool = False,
    reason: str = "",
) -> StockDocument:
    initial = session.get(StockDocument, document_id)
    if not initial or not initial.work_order_id:
        raise HTTPException(404, "生产库存单据不存在")
    work = work_access(session, user, initial.work_order_id, lock=True)
    doc = session.exec(
        select(StockDocument)
        .where(col(StockDocument.id) == document_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    warehouse_access(
        session,
        user,
        doc.warehouse_id,
        "inventory.reverse" if reverse else stock_permission(doc.kind),
    )
    if doc.kind not in ("material_issue", "material_return", "finished_receipt"):
        raise HTTPException(409, "单据类型不属于领退料")
    target, expected = ("reversed", "confirmed") if reverse else ("confirmed", "draft")
    if doc.status == target:
        return doc
    if (
        work.status not in ("released", "in_progress", "partial", "completed")
        or doc.status != expected
        or doc.version != version
        or (reverse and not reason.strip())
    ):
        raise HTTPException(409, "工单或库存单据不允许此操作")
    if (
        reverse
        and doc.kind == "material_issue"
        and (
            work.completed_quantity + work.rejected_quantity > 0
            or session.exec(
                select(StockDocument).where(
                    col(StockDocument.original_issue_id) == doc.id,
                    col(StockDocument.kind) == "material_return",
                    col(StockDocument.status) == "confirmed",
                )
            ).first()
        )
    ):
        raise HTTPException(409, "已用于生产或存在有效退料，不能直接冲销原领料")
    if not reverse and doc.kind == "material_issue" and work.status == "completed":
        raise HTTPException(409, "已完成工单不能继续领料")
    receipt_quantity = Decimal("0")
    if doc.kind == "finished_receipt":
        entries = document_lines(session, doc.id)
        if len(entries) != 1 or entries[0].item_id != work.item_id:
            raise HTTPException(409, "成品入库来源或物品无效")
        receipt_quantity = entries[0].quantity * (-1 if reverse else 1)
        if (
            not 0
            <= work.received_quantity + receipt_quantity
            <= work.completed_quantity
        ):
            raise HTTPException(409, "成品入库超过合格完成的可入库数量")
    if not reverse and doc.kind == "material_return":
        original = session.get(StockDocument, doc.original_issue_id)
        if not original or original.status != "confirmed":
            raise HTTPException(409, "原领料已失效")
        original_quantities: dict[uuid.UUID, Decimal] = {}
        for line in document_lines(session, original.id):
            original_quantities[line.item_id] = (
                original_quantities.get(line.item_id, Decimal("0")) + line.quantity
            )
        requested: dict[uuid.UUID, Decimal] = {}
        for line in document_lines(session, doc.id):
            requested[line.item_id] = (
                requested.get(line.item_id, Decimal("0")) + line.quantity
            )
        other_returns = session.exec(
            select(StockDocument).where(
                col(StockDocument.original_issue_id) == original.id,
                col(StockDocument.kind) == "material_return",
                col(StockDocument.status) == "confirmed",
            )
        ).all()
        for other in other_returns:
            for line in document_lines(session, other.id):
                requested[line.item_id] = (
                    requested.get(line.item_id, Decimal("0")) + line.quantity
                )
        if any(
            q > original_quantities.get(i, Decimal("0")) for i, q in requested.items()
        ):
            raise HTTPException(409, "退料超过原领料的可退数量")
    try:
        doc.reversal_reason = reason if reverse else ""
        apply_movement(session, user, doc, reverse)
        if receipt_quantity:
            work.received_quantity += receipt_quantity
            work.version += 1
            session.add(work)
        doc.status, doc.version = target, doc.version + 1
        doc.confirmed_at = doc.confirmed_at or get_datetime_utc()
        if work.status == "released" and not reverse:
            work.status = "in_progress"
            work.version += 1
            session.add(work)
        session.add(doc)
        record(
            session,
            user,
            "stock.reverse" if reverse else "stock.confirm",
            "stock_document",
            doc.id,
            doc.code,
            {"status": expected},
            {"status": target, "reason": reason},
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "生产库存事务失败，已完整回滚")
    session.refresh(doc)
    return doc


def record_production(
    session: Session, user: User, work_order_id: uuid.UUID, data: RecordCreate
) -> ProductionRecord:
    work = work_access(session, user, work_order_id, "production.record", lock=True)
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    existing = session.exec(
        select(ProductionRecord).where(
            col(ProductionRecord.request_id) == data.request_id
        )
    ).first()
    if existing:
        if (
            existing.created_by != user.id
            or existing.request_hash != digest
            or existing.work_order_id != work.id
        ):
            raise HTTPException(409, "生产记录请求标识被不同内容使用")
        return existing
    if work.status not in ("released", "in_progress", "partial"):
        raise HTTPException(409, "工单状态不允许登记生产")
    total = (
        work.completed_quantity
        + work.rejected_quantity
        + data.good_quantity
        + data.rejected_quantity
    )
    if total > work.planned_quantity:
        raise HTTPException(409, "累计生产数量超过计划；超计划规则尚未开放")
    employee = employee_for(session, user)
    if not employee:
        raise HTTPException(422, "记录生产必须关联在职执行员工")
    before = str(work.completed_quantity)
    work.completed_quantity += data.good_quantity
    work.rejected_quantity += data.rejected_quantity
    work.status = (
        "completed"
        if total == work.planned_quantity
        else "partial"
        if work.completed_quantity > 0
        else "in_progress"
    )
    work.version += 1
    obj = ProductionRecord(
        request_id=data.request_id,
        request_hash=digest,
        work_order_id=work.id,
        production_date=data.production_date,
        executor_id=employee.id,
        good_quantity=data.good_quantity,
        rejected_quantity=data.rejected_quantity,
        cumulative_good=work.completed_quantity,
        notes=data.notes,
        created_by=user.id,
    )
    session.add(work)
    session.add(obj)
    record(
        session,
        user,
        "production.record",
        "production_record",
        obj.id,
        work.code,
        {"completed_quantity": before},
        {
            "completed_quantity": str(work.completed_quantity),
            "good_quantity": str(data.good_quantity),
            "rejected_quantity": str(data.rejected_quantity),
            "notes": data.notes,
        },
    )
    commit(session)
    session.refresh(obj)
    return obj


def finished_receipt(
    session: Session, user: User, work_order_id: uuid.UUID, data: FinishedReceiptCreate
) -> StockDocument:
    work = work_access(session, user, work_order_id, "production.manage", lock=True)
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    existing = session.exec(
        select(StockDocument).where(col(StockDocument.request_id) == data.request_id)
    ).first()
    if existing:
        if (
            existing.created_by != user.id
            or existing.request_hash != digest
            or existing.work_order_id != work.id
        ):
            raise HTTPException(409, "入库请求标识被不同内容使用")
        return existing
    if (
        work.status not in ("partial", "completed", "in_progress")
        or data.quantity > work.completed_quantity - work.received_quantity
    ):
        raise HTTPException(409, "没有足够的合格完成数量可申请入库")
    warehouse = session.exec(
        select(Warehouse)
        .where(col(Warehouse.id) == data.warehouse_id)
        .with_for_update()
    ).first()
    if (
        not warehouse
        or not warehouse.is_active
        or warehouse.warehouse_type not in ("finished", "general")
    ):
        raise HTTPException(422, "请选择启用的成品仓或综合仓")
    doc = StockDocument(
        code=data.code.upper(),
        request_id=data.request_id,
        request_hash=digest,
        warehouse_id=warehouse.id,
        kind="finished_receipt",
        business_date=data.business_date,
        source_description=data.source_description,
        work_order_id=work.id,
        created_by=user.id,
    )
    session.add(doc)
    try:
        session.flush()
        session.add(
            StockLine(
                document_id=doc.id,
                item_id=work.item_id,
                item_code=work.item_code,
                item_name=work.item_name,
                unit_id=work.unit_id,
                unit_name=work.unit_name,
                quantity=data.quantity,
            )
        )
        record(
            session,
            user,
            "production.receipt.request",
            "stock_document",
            doc.id,
            doc.code,
            {},
            {"source": work.code, "quantity": str(data.quantity)},
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "成品入库单号或请求重复，已回滚")
    session.refresh(doc)
    return doc
