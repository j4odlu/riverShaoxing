import hashlib
import json
import uuid

from fastapi import HTTPException
from pydantic import BaseModel
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem
from app.modules.customers.models import Customer
from app.modules.feedback.models import ServiceRouting
from app.modules.feedback.policy import feedback_access
from app.modules.feedback.service import commit
from app.modules.laboratory.models import (
    ExecutionInput,
    LabAction,
    LabCreate,
    LabExecution,
    LabHistory,
    LabRequest,
    LabUpdate,
)
from app.modules.laboratory.policy import internal_access, lab_access
from app.modules.organization.models import Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.sales.models import FulfillmentTask
from app.modules.service_records.policy import customer_scope, service_access
from app.modules.shipping.models import ShippingEvent


def digest(data: BaseModel) -> str:
    return hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()


def lock_customer(session: Session, customer_id: uuid.UUID) -> None:
    session.exec(
        select(Customer).where(col(Customer.id) == customer_id).with_for_update()
    ).one()


def task_for(session: Session, obj: LabRequest) -> FulfillmentTask | None:
    return session.exec(
        select(FulfillmentTask)
        .where(
            col(FulfillmentTask.kind) == "laboratory",
            col(FulfillmentTask.source_id) == obj.id,
        )
        .with_for_update()
    ).first()


def save_request(
    session: Session,
    user: User,
    data: LabCreate | LabUpdate,
    object_id: uuid.UUID | None = None,
) -> LabRequest:
    permission = "lab.update" if object_id else "lab.create"
    require(session, user, "lab.read")
    require(session, user, permission)
    initial = lab_access(session, user, object_id, permission) if object_id else None
    if initial and initial.customer_id != data.customer_id:
        raise HTTPException(422, "实验申请客户不可更换，请有原因取消后重建")
    customer = session.exec(
        select(Customer)
        .where(
            col(Customer.id) == data.customer_id,
            customer_scope(session, user, "lab.read"),
            customer_scope(session, user, permission),
        )
        .with_for_update()
    ).first()
    if not customer or not customer.is_active:
        raise HTTPException(404, "客户不存在、停用或未授权")
    obj = lab_access(session, user, object_id, permission, True) if object_id else None
    if isinstance(data, LabCreate):
        existing = session.exec(
            select(LabRequest).where(col(LabRequest.request_id) == data.request_id)
        ).first()
        if existing:
            if existing.created_by != user.id or existing.request_hash != digest(data):
                raise HTTPException(409, "请求标识已用于不同内容")
            return lab_access(session, user, existing.id)
    elif (
        not obj
        or obj.status not in ("draft", "returned")
        or obj.version != data.version
    ):
        raise HTTPException(409, "仅当前版本草稿/退回申请可编辑")
    if data.service_id:
        source = service_access(session, user, data.service_id)
        if source.customer_id != customer.id or source.status != "submitted":
            raise HTTPException(422, "关联服务须为同客户已提交记录")
    if data.feedback_id:
        feedback = feedback_access(session, user, data.feedback_id)
        if feedback.customer_id != customer.id or feedback.status in (
            "draft",
            "cancelled",
        ):
            raise HTTPException(422, "关联反馈须为同客户有效已提交记录")
        if (
            data.service_id
            and feedback.service_id
            and feedback.service_id != data.service_id
        ):
            raise HTTPException(422, "反馈与服务来源不一致")
    if len(set(data.product_ids)) != len(data.product_ids):
        raise HTTPException(422, "产品不能重复")
    products = []
    for object_id_item in data.product_ids:
        item = session.get(CatalogItem, object_id_item)
        if not item or not item.is_active:
            raise HTTPException(422, "涉及产品不存在或已停用")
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
        raise HTTPException(422, "申请人须关联员工")
    before = (
        obj.model_dump(mode="json", exclude={"request_hash", "request_id"})
        if obj
        else {}
    )
    values = data.model_dump(exclude={"request_id", "version", "product_ids"})
    values["code"] = data.code.upper()
    if obj:
        obj.sqlmodel_update(values)
        obj.version += 1
    else:
        assert isinstance(data, LabCreate)
        obj = LabRequest(
            **values,
            request_id=data.request_id,
            request_hash=digest(data),
            customer_code=customer.code,
            customer_name=customer.name,
            applicant_id=actor.id,
            sales_employee_id=customer.sales_employee_id,
            technical_employee_id=customer.technical_employee_id,
            created_by=user.id,
        )
    obj.products = products
    obj.updated_at = get_datetime_utc()
    session.add(obj)
    record(
        session,
        user,
        "lab.save",
        "lab_request",
        obj.id,
        obj.code,
        before,
        obj.model_dump(mode="json", exclude={"request_hash", "request_id"}),
    )
    commit(session)
    session.refresh(obj)
    return obj


def change_request(
    session: Session, user: User, object_id: uuid.UUID, action: str, data: LabAction
) -> LabRequest:
    permission = {
        "submit": "lab.submit",
        "cancel": "lab.cancel",
        "receive": "lab.receive",
        "return": "lab.receive",
        "assign": "lab.assign",
        "start": "lab.work",
        "complete": "lab.work",
    }[action]
    initial = lab_access(session, user, object_id, permission)
    lock_customer(session, initial.customer_id)
    obj = lab_access(session, user, object_id, permission, True)
    task = task_for(session, obj)
    targets = {
        "submit": "submitted",
        "cancel": "cancelled",
        "receive": "received",
        "return": "returned",
        "assign": "assigned",
        "start": "processing",
        "complete": "execution_completed",
    }
    target = targets[action]
    if (
        action in ("submit", "receive", "start", "complete", "cancel")
        and obj.status == target
    ):
        return obj
    if (
        action == "assign"
        and obj.status == "assigned"
        and obj.assignee_id == data.assignee_id
        and obj.planned_date == data.planned_date
    ):
        return obj
    if obj.version != data.version:
        raise HTTPException(409, "实验申请已更新，请刷新")
    allowed = {
        "submit": {"draft", "returned"},
        "cancel": {"draft", "returned", "submitted", "received", "assigned"},
        "receive": {"submitted"},
        "return": {"submitted", "received", "assigned"},
        "assign": {"received", "assigned", "processing"},
        "start": {"assigned"},
        "complete": {"processing"},
    }
    if obj.status not in allowed[action]:
        raise HTTPException(409, "当前实验状态不允许该操作")
    if action in ("return", "cancel") and not data.reason.strip():
        raise HTTPException(422, "请填写原因")
    actor = employee_for(session, user)
    if not actor:
        raise HTTPException(422, "请关联员工")
    previous = obj.status
    if action == "submit":
        routing = session.get(ServiceRouting, 1)
        if not routing or not routing.lab_department_id:
            raise HTTPException(409, "管理员尚未配置实验室接收部门")
        obj.lab_department_id = routing.lab_department_id
        obj.submitted_at = get_datetime_utc()
        obj.assignee_id = None
        obj.planned_date = None
        if not task:
            task = FulfillmentTask(
                kind="laboratory",
                source_id=obj.id,
                customer_id=obj.customer_id,
                department_id=obj.lab_department_id,
            )
        task.department_id = obj.lab_department_id
        task.status = "pending"
        task.assignee_id = None
    if action == "assign":
        person = session.get(Employee, data.assignee_id) if data.assignee_id else None
        account = (
            session.get(User, person.user_id) if person and person.user_id else None
        )
        if (
            not person
            or not person.is_active
            or person.department_id != obj.lab_department_id
            or not account
            or not account.is_active
            or not any("lab.work" in r.permissions for r in roles_for(session, account))
            or not any("lab.read" in r.permissions for r in roles_for(session, account))
        ):
            raise HTTPException(
                422, "实验人员须为接收部门启用员工并具有实验读/执行权限"
            )
        if not data.planned_date:
            raise HTTPException(422, "请填写计划完成日期")
        if obj.assignee_id and not data.reason.strip():
            raise HTTPException(422, "重新分派须填写原因")
        obj.assignee_id = person.id
        obj.planned_date = data.planned_date
        assert task
        task.assignee_id = person.id
        task.status = "received"
    if action in ("return", "cancel"):
        if session.exec(
            select(LabExecution).where(col(LabExecution.lab_id) == obj.id)
        ).first():
            raise HTTPException(
                409, "已有实验执行历史，不能普通退回或取消；请保留历史继续记录"
            )
        if task:
            task.status = "returned" if action == "return" else "cancelled"
        if action == "return":
            obj.assignee_id = None
            obj.planned_date = None
        if task and action == "return":
            task.assignee_id = None
    if action == "receive":
        assert task
        task.status = "received"
        task.received_by = user.id
        task.received_at = get_datetime_utc()
    if action == "start":
        assert task
        task.status = "processing"
    if action == "complete":
        latest = session.exec(
            select(LabExecution)
            .where(col(LabExecution.lab_id) == obj.id)
            .order_by(col(LabExecution.created_at).desc())
        ).first()
        if not latest or latest.outcome != "success":
            raise HTTPException(409, "须先保存有效成功执行记录；失败可追加重新实验记录")
        assert task
        task.status = "awaiting_report"
        obj.execution_completed_at = get_datetime_utc()
    if task:
        session.add(task)
    obj.status = target
    obj.version += 1
    obj.updated_at = get_datetime_utc()
    session.add(obj)
    history = LabHistory(
        lab_id=obj.id,
        sequence=obj.version,
        action=action,
        from_status=previous,
        to_status=obj.status,
        actor_id=actor.id,
        assignee_id=obj.assignee_id,
        reason=data.reason,
    )
    session.add(history)
    record(
        session,
        user,
        "lab." + action,
        "lab_request",
        obj.id,
        obj.code,
        {"status": previous},
        {"status": obj.status},
        context={
            "reason": data.reason,
            "assignee_id": str(obj.assignee_id) if obj.assignee_id else None,
            "planned_date": str(obj.planned_date) if obj.planned_date else None,
        },
    )
    if action in ("submit", "assign", "return"):
        session.add(
            ShippingEvent(
                source_type="lab_request",
                source_id=obj.id,
                kind=f"lab.{action}:{obj.version}",
            )
        )
    commit(session)
    session.refresh(obj)
    return obj


def add_execution(
    session: Session, user: User, object_id: uuid.UUID, data: ExecutionInput
) -> LabExecution:
    initial = lab_access(session, user, object_id, "lab.work")
    lock_customer(session, initial.customer_id)
    obj = lab_access(session, user, object_id, "lab.work", True)
    internal_access(session, user, obj, "lab.work")
    existing = session.exec(
        select(LabExecution).where(col(LabExecution.request_id) == data.request_id)
    ).first()
    if existing:
        if (
            existing.lab_id != obj.id
            or existing.created_by != user.id
            or existing.request_hash != digest(data)
        ):
            raise HTTPException(409, "执行请求标识已用于不同内容")
        return existing
    if obj.status != "processing":
        raise HTTPException(409, "仅执行中的实验可追加执行记录")
    actor = employee_for(session, user)
    if not actor:
        raise HTTPException(422, "执行人员须关联员工")
    execution = LabExecution(
        **data.model_dump(),
        lab_id=obj.id,
        request_hash=digest(data),
        executor_id=actor.id,
        created_by=user.id,
    )
    session.add(execution)
    record(
        session,
        user,
        "lab.execution",
        "lab_execution",
        execution.id,
        obj.code,
        {},
        execution.model_dump(
            mode="json", exclude={"request_id", "request_hash", "created_by"}
        ),
    )
    commit(session)
    session.refresh(execution)
    return execution
