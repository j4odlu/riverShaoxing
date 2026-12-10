import hashlib
import json
import uuid

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem
from app.modules.customers.models import Customer
from app.modules.feedback.models import (
    BusinessFeedback,
    FeedbackAction,
    FeedbackCreate,
    FeedbackHistory,
    FeedbackUpdate,
    ServiceRouting,
)
from app.modules.feedback.policy import feedback_access
from app.modules.organization.models import Department, Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.sales.models import FulfillmentTask, SalesOrder
from app.modules.service_records.policy import customer_scope, service_access
from app.modules.shipping.models import ShippingEvent


def event(session: Session, obj: BusinessFeedback, kind: str) -> None:
    session.add(
        ShippingEvent(
            source_type="feedback",
            source_id=obj.id,
            kind=f"feedback.{kind}:{obj.version}",
        )
    )


def commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "业务编号、请求或并发状态冲突，已回滚")


def save_feedback(
    session: Session,
    user: User,
    data: FeedbackCreate | FeedbackUpdate,
    object_id: uuid.UUID | None = None,
) -> BusinessFeedback:
    permission = "feedback.update" if object_id else "feedback.create"
    require(session, user, "feedback.read")
    require(session, user, permission)
    previous = (
        feedback_access(session, user, object_id, permission) if object_id else None
    )
    if previous and previous.customer_id != data.customer_id:
        raise HTTPException(422, "草稿客户不可更换，请取消后重建")
    customer = session.exec(
        select(Customer)
        .where(
            col(Customer.id) == data.customer_id,
            customer_scope(session, user, "feedback.read"),
            customer_scope(session, user, permission),
        )
        .with_for_update()
    ).first()
    if not customer or not customer.is_active:
        raise HTTPException(404, "客户不存在、已停用或未授权")
    obj = (
        feedback_access(session, user, object_id, permission, True)
        if object_id
        else None
    )
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    if isinstance(data, FeedbackCreate):
        existing = session.exec(
            select(BusinessFeedback).where(
                col(BusinessFeedback.request_id) == data.request_id
            )
        ).first()
        if existing:
            if existing.created_by != user.id or existing.request_hash != digest:
                raise HTTPException(409, "请求标识已用于不同内容")
            return feedback_access(session, user, existing.id)
    elif not obj or obj.status != "draft" or obj.version != data.version:
        raise HTTPException(409, "仅当前版本草稿可编辑")
    if data.order_id:
        order = session.get(SalesOrder, data.order_id)
        if not order or order.customer_id != customer.id or order.status == "draft":
            raise HTTPException(422, "订单须为同客户已确认/历史订单")
    if data.service_id:
        source = service_access(session, user, data.service_id)
        if source.customer_id != customer.id or source.status != "submitted":
            raise HTTPException(422, "服务须为同客户已提交记录")
    if len(set(data.product_ids)) != len(data.product_ids):
        raise HTTPException(422, "产品不能重复")
    products = []
    for item_id in data.product_ids:
        item = session.get(CatalogItem, item_id)
        if not item or not item.is_active:
            raise HTTPException(422, "产品不存在或已停用")
        products.append(
            {
                "id": str(item.id),
                "code": item.code,
                "name": item.name,
                "specification": item.specification,
            }
        )
    actor = employee_for(session, user)
    if not actor:
        raise HTTPException(422, "请关联员工")
    before = (
        obj.model_dump(mode="json", exclude={"request_id", "request_hash"})
        if obj
        else {}
    )
    values = data.model_dump(exclude={"request_id", "version", "product_ids"})
    values["code"] = data.code.upper()
    if obj:
        obj.sqlmodel_update(values)
        obj.version += 1
    else:
        assert isinstance(data, FeedbackCreate)
        obj = BusinessFeedback(
            **values,
            request_id=data.request_id,
            request_hash=digest,
            customer_code=customer.code,
            customer_name=customer.name,
            creator_id=actor.id,
            created_by=user.id,
        )
    obj.products = products
    obj.updated_at = get_datetime_utc()
    session.add(obj)
    record(
        session,
        user,
        "feedback.save",
        "feedback",
        obj.id,
        obj.code,
        before,
        obj.model_dump(mode="json", exclude={"request_id", "request_hash"}),
    )
    commit(session)
    session.refresh(obj)
    return obj


def act(
    session: Session,
    user: User,
    object_id: uuid.UUID,
    action: str,
    data: FeedbackAction,
) -> BusinessFeedback:
    permission = {
        "submit": "feedback.submit",
        "cancel": "feedback.update",
        "receive": "feedback.receive",
        "assign": "feedback.assign",
        "start": "feedback.work",
        "progress": "feedback.work",
        "resolve": "feedback.work",
        "close": "feedback.close",
        "return": "feedback.close",
    }[action]
    initial = feedback_access(session, user, object_id, permission)
    session.exec(
        select(Customer)
        .where(col(Customer.id) == initial.customer_id)
        .with_for_update()
    ).one()
    obj = feedback_access(session, user, object_id, permission, True)
    task = session.exec(
        select(FulfillmentTask)
        .where(
            col(FulfillmentTask.kind) == "feedback",
            col(FulfillmentTask.source_id) == obj.id,
        )
        .with_for_update()
    ).first()
    targets = {
        "submit": "submitted",
        "cancel": "cancelled",
        "receive": "received",
        "assign": "assigned",
        "start": "processing",
        "resolve": "resolved",
        "close": "closed",
        "return": "assigned",
    }
    target = targets.get(action, obj.status)
    # A repeated transition to the same destination is an authenticated no-op.
    if (
        action in ("submit", "receive", "start", "resolve", "close", "cancel")
        and obj.status == target
    ):
        return obj
    if (
        action == "assign"
        and obj.status == "assigned"
        and obj.department_id == data.department_id
        and obj.assignee_id == data.assignee_id
    ):
        return obj
    if obj.version != data.version:
        raise HTTPException(409, "反馈已被更新，请刷新")
    allowed = {
        "submit": {"draft"},
        "cancel": {"draft"},
        "receive": {"submitted"},
        "assign": {"received", "assigned", "processing"},
        "start": {"assigned"},
        "progress": {"assigned", "processing"},
        "resolve": {"assigned", "processing"},
        "close": {"resolved"},
        "return": {"resolved"},
    }
    if obj.status not in allowed[action]:
        raise HTTPException(409, "反馈当前状态不允许此操作")
    if action in ("cancel", "return") and not data.reason.strip():
        raise HTTPException(422, "请填写原因")
    if action in ("progress", "resolve") and not data.content.strip():
        raise HTTPException(422, "请填写真实处理过程或结果")
    actor = employee_for(session, user)
    if not actor:
        raise HTTPException(422, "请关联员工")
    previous = obj.status
    before = {
        "status": previous,
        "department_id": str(obj.department_id) if obj.department_id else None,
        "assignee_id": str(obj.assignee_id) if obj.assignee_id else None,
    }
    if action == "submit":
        routing = session.get(ServiceRouting, 1)
        if not routing:
            raise HTTPException(409, "管理员尚未配置总经办接收部门")
        obj.office_department_id = routing.office_department_id
        obj.submitted_at = get_datetime_utc()
        if not task:
            task = FulfillmentTask(
                kind="feedback",
                source_id=obj.id,
                customer_id=obj.customer_id,
                order_id=None,
                department_id=routing.office_department_id,
            )
            session.add(task)
    if action == "assign":
        department = (
            session.get(Department, data.department_id) if data.department_id else None
        )
        person = session.get(Employee, data.assignee_id) if data.assignee_id else None
        account = (
            session.get(User, person.user_id) if person and person.user_id else None
        )
        if (
            not department
            or not person
            or not person.is_active
            or person.department_id != department.id
            or not account
            or not account.is_active
            or not any(
                "feedback.work" in r.permissions for r in roles_for(session, account)
            )
            or not any(
                "feedback.read" in r.permissions for r in roles_for(session, account)
            )
        ):
            raise HTTPException(422, "处理人须为责任部门启用员工并具有反馈读/处理角色")
        if obj.assignee_id and not data.reason.strip():
            raise HTTPException(422, "重新分派须填写原因")
        obj.department_id = department.id
        obj.assignee_id = person.id
        assert task
        task.department_id = department.id
        task.assignee_id = person.id
        task.status = "received"
        task.received_by = user.id
        task.received_at = get_datetime_utc()
    assert task or action == "cancel"
    if task:
        if action == "receive":
            task.status = "received"
            task.received_by = user.id
            task.received_at = get_datetime_utc()
        elif action in ("start", "progress"):
            task.status = "processing"
        elif action == "resolve":
            task.status = "resolved"
        elif action == "close":
            task.status = "completed"
        elif action == "return":
            task.status = "received"
            obj.completed_at = None
        session.add(task)
    if action == "progress":
        target = "processing"
    obj.status = target
    obj.version += 1
    obj.updated_at = get_datetime_utc()
    if action == "resolve":
        obj.result = data.content
        obj.completed_at = get_datetime_utc()
    session.add(obj)
    history = FeedbackHistory(
        feedback_id=obj.id,
        sequence=obj.version,
        action=action,
        from_status=previous,
        to_status=obj.status,
        actor_id=actor.id,
        department_id=obj.department_id,
        assignee_id=obj.assignee_id,
        reason=data.reason,
        content=data.content,
    )
    session.add(history)
    record(
        session,
        user,
        "feedback." + action,
        "feedback",
        obj.id,
        obj.code,
        before,
        {
            "status": obj.status,
            "department_id": str(obj.department_id) if obj.department_id else None,
            "assignee_id": str(obj.assignee_id) if obj.assignee_id else None,
        },
        context={
            "reason": data.reason,
            "content": data.content,
            "history_id": str(history.id),
        },
    )
    if action in ("submit", "assign", "resolve", "close", "return"):
        event(session, obj, action)
    commit(session)
    session.refresh(obj)
    return obj
