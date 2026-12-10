import hashlib
import json
import uuid

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem
from app.modules.customers.models import Customer
from app.modules.organization.policy import employee_for, require
from app.modules.sales.models import OrderAction, SalesOrder
from app.modules.service_records.models import (
    ServiceCreate,
    ServiceProduct,
    ServiceRecord,
    ServiceSupplement,
    ServiceUpdate,
    SupplementCreate,
)
from app.modules.service_records.policy import customer_scope, service_access
from app.modules.shipping.models import ShippingEvent


def save_record(
    session: Session,
    user: User,
    data: ServiceCreate | ServiceUpdate,
    object_id: uuid.UUID | None = None,
) -> ServiceRecord:
    permission = "services.update" if object_id else "services.create"
    require(session, user, permission)
    require(session, user, "services.read")
    old = service_access(session, user, object_id, permission) if object_id else None
    if old and data.customer_id != old.customer_id:
        raise HTTPException(422, "草稿客户不可更换，请有原因取消后重建")
    customer = session.exec(
        select(Customer)
        .where(
            col(Customer.id) == data.customer_id,
            customer_scope(session, user, "services.read"),
            customer_scope(session, user, permission),
        )
        .with_for_update()
    ).first()
    if not customer or not customer.is_active:
        raise HTTPException(404, "客户不存在、已停用或不在服务授权范围")
    obj = (
        service_access(session, user, object_id, permission, lock=True)
        if object_id
        else None
    )
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    if isinstance(data, ServiceCreate):
        existing = session.exec(
            select(ServiceRecord).where(
                col(ServiceRecord.request_id) == data.request_id
            )
        ).first()
        if existing:
            if existing.created_by != user.id or existing.request_hash != digest:
                raise HTTPException(409, "服务请求标识被不同内容使用")
            return service_access(session, user, existing.id)
    elif not obj or obj.status != "draft" or obj.version != data.version:
        raise HTTPException(409, "仅当前版本草稿可直接编辑，已提交请追加补充/纠错")
    if data.order_id:
        order = session.get(SalesOrder, data.order_id)
        if not order or order.customer_id != customer.id or order.status == "draft":
            raise HTTPException(422, "关联订单须为同客户已确认或历史取消订单")
    if len(set(data.product_ids)) != len(data.product_ids):
        raise HTTPException(422, "涉及产品不能重复")
    products = []
    for item_id in data.product_ids:
        item = session.get(CatalogItem, item_id)
        if not item or not item.is_active:
            raise HTTPException(422, "涉及产品不存在或停用")
        products.append(item)
    employee = employee_for(session, user)
    if not employee:
        raise HTTPException(422, "服务执行人员必须关联员工")
    before = (
        obj.model_dump(mode="json", exclude={"request_id", "request_hash"})
        if obj
        else {}
    )
    if obj:
        before["products"] = [
            p.model_dump(mode="json", exclude={"id", "service_id"})
            for p in session.exec(
                select(ServiceProduct).where(col(ServiceProduct.service_id) == obj.id)
            ).all()
        ]
    values = data.model_dump(exclude={"version", "request_id", "product_ids"})
    if obj:
        obj.sqlmodel_update(values)
        obj.version += 1
    else:
        assert isinstance(data, ServiceCreate)
        obj = ServiceRecord(
            **values,
            request_id=data.request_id,
            request_hash=digest,
            customer_code=customer.code,
            customer_name=customer.name,
            sales_employee_id=customer.sales_employee_id,
            responsible_technical_id=customer.technical_employee_id,
            technical_employee_id=employee.id,
            created_by=user.id,
        )
    obj.code = obj.code.upper()
    obj.updated_at = get_datetime_utc()
    session.add(obj)
    try:
        session.flush()
        session.exec(
            delete(ServiceProduct).where(col(ServiceProduct.service_id) == obj.id)
        )
        for product in products:
            session.add(
                ServiceProduct(
                    service_id=obj.id,
                    item_id=product.id,
                    code=product.code,
                    name=product.name,
                    specification=product.specification,
                )
            )
        record(
            session,
            user,
            "service.save",
            "service_record",
            obj.id,
            obj.code,
            before,
            {
                **obj.model_dump(mode="json", exclude={"request_id", "request_hash"}),
                "products": [
                    {
                        "item_id": str(p.id),
                        "code": p.code,
                        "name": p.name,
                        "specification": p.specification,
                    }
                    for p in products
                ],
            },
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "服务编号或请求重复，已回滚")
    session.refresh(obj)
    return obj


def change_record(
    session: Session, user: User, object_id: uuid.UUID, action: str, data: OrderAction
) -> ServiceRecord:
    initial = service_access(
        session,
        user,
        object_id,
        "services.submit" if action == "submit" else "services.update",
    )
    session.exec(
        select(Customer)
        .where(col(Customer.id) == initial.customer_id)
        .with_for_update()
    ).one()
    obj = service_access(
        session,
        user,
        object_id,
        "services.submit" if action == "submit" else "services.update",
        lock=True,
    )
    target = "submitted" if action == "submit" else "cancelled"
    if obj.status == target:
        return obj
    if (
        obj.status != "draft"
        or obj.version != data.version
        or (action == "cancel" and not data.reason.strip())
    ):
        raise HTTPException(409, "服务状态、版本或原因不允许该操作")
    obj.status = target
    obj.version += 1
    obj.updated_at = get_datetime_utc()
    if action == "submit":
        obj.submitted_at = get_datetime_utc()
        session.add(
            ShippingEvent(
                source_type="service_record", source_id=obj.id, kind="service.submitted"
            )
        )
    session.add(obj)
    record(
        session,
        user,
        f"service.{action}",
        "service_record",
        obj.id,
        obj.code,
        {"status": "draft"},
        {"status": target, "reason": data.reason},
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "服务提交事务失败，已回滚")
    session.refresh(obj)
    return obj


def supplement(
    session: Session, user: User, object_id: uuid.UUID, data: SupplementCreate
) -> ServiceRecord:
    initial = service_access(session, user, object_id, "services.supplement")
    session.exec(
        select(Customer)
        .where(col(Customer.id) == initial.customer_id)
        .with_for_update()
    ).one()
    obj = service_access(session, user, object_id, "services.supplement", lock=True)
    if obj.status != "submitted":
        raise HTTPException(409, "仅已提交服务可追加补充，不覆盖原文")
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    existing = session.exec(
        select(ServiceSupplement).where(
            col(ServiceSupplement.request_id) == data.request_id
        )
    ).first()
    if existing:
        if (
            existing.service_id != obj.id
            or existing.created_by != user.id
            or existing.request_hash != digest
        ):
            raise HTTPException(409, "补充请求标识内容不同")
        return obj
    employee = employee_for(session, user)
    if not employee:
        raise HTTPException(422, "补充须关联员工")
    entry = ServiceSupplement(
        **data.model_dump(),
        request_hash=digest,
        service_id=obj.id,
        author_id=employee.id,
        created_by=user.id,
    )
    session.add(entry)
    obj.updated_at = get_datetime_utc()
    obj.version += 1
    session.add(obj)
    session.add(
        ShippingEvent(
            source_type="service_record",
            source_id=obj.id,
            kind=f"service.supplement:{entry.id.hex}",
        )
    )
    record(
        session,
        user,
        "service.supplement",
        "service_supplement",
        entry.id,
        obj.code,
        {},
        {"reason": data.reason, "content": data.content},
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "补充事务冲突，已回滚")
    session.refresh(obj)
    return obj
